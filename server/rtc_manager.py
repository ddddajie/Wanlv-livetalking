###############################################################################
#  WebRTC 连接管理 + RTC 音频/视频接收
###############################################################################

import json
import asyncio
import time

from aiohttp import web
from aiortc import RTCPeerConnection, RTCSessionDescription, RTCIceServer, RTCConfiguration
from aiortc.rtcrtpsender import RTCRtpSender

from utils.logger import logger


# def _rand_session_id(n: int = 6) -> int:
#     """生成 N 位随机 session ID"""
#     return random.randint(10 ** (n - 1), 10 ** n - 1)


from server.session_manager import session_manager

class RTCManager:
    """
    WebRTC 连接管理器。
    
    管理 PeerConnection 生命周期、音视频轨道收发、DataChannel。
    """

    def __init__(self, opt):
        """
        Args:
            opt: 全局配置
        """
        self.opt = opt
        self.pcs: set = set()

    async def handle_offer(self, request):
        """处理 WebRTC offer 信令"""
        try:
            return await asyncio.wait_for(
                self._handle_offer(request),
                timeout=float(getattr(self.opt, "offer_timeout", 10.0)),
            )
        except asyncio.TimeoutError:
            logger.warning("/offer timeout after %.2fs", float(getattr(self.opt, "offer_timeout", 10.0)))
            return web.Response(
                content_type="application/json",
                text=json.dumps({"code": -1, "msg": "offer timeout"}),
            )
        except Exception as e:
            logger.exception("/offer exception:")
            return web.Response(
                content_type="application/json",
                text=json.dumps({"code": -1, "msg": str(e)}),
            )

    async def _handle_offer(self, request):
        """处理 WebRTC offer 信令"""
        total_start = time.perf_counter()
        params = await request.json()
        offer = RTCSessionDescription(sdp=params["sdp"], type=params["type"])

        if False: # 不再由 RTCManager 控制 max_session，让业务逻辑或SessionManager 控制
            logger.info('reach max session')
            return web.Response(
                content_type="application/json",
                text=json.dumps({"code": -1, "msg": "reach max session"}),
            )

        #sessionid = _rand_session_id()

        step_start = time.perf_counter()
        sessionid, pooled = await session_manager.acquire_session(params)
        avatar_session = session_manager.get_session(sessionid)
        logger.info('offer sessionid=%d pooled=%s acquire=%.4fs', sessionid, pooled, time.perf_counter() - step_start)

        step_start = time.perf_counter()
        ice_servers = self._build_ice_servers()
        pc = RTCPeerConnection(configuration=RTCConfiguration(iceServers=ice_servers))
        self.pcs.add(pc)
        player = None
        released = False
        logger.info('offer sessionid=%d pc_created=%.4fs ice_servers=%d', sessionid, time.perf_counter() - step_start, len(ice_servers))

        async def release_current_session():
            nonlocal released
            if released:
                return
            released = True
            if player is not None:
                player.close()
            session_manager.release_session(sessionid)

        @pc.on("connectionstatechange")
        async def on_connectionstatechange():
            logger.info("Connection state is %s", pc.connectionState)
            if pc.connectionState in ("failed", "closed"):
                await pc.close()
                self.pcs.discard(pc)
                await release_current_session()

        # 添加发送轨道
        from server.webrtc import HumanPlayer
        player = HumanPlayer(avatar_session)
        pc.addTrack(player.audio)
        pc.addTrack(player.video)

        # 设置编解码器偏好
        capabilities = RTCRtpSender.getCapabilities("video")
        preferences = list(filter(lambda x: x.name == "H264", capabilities.codecs))
        preferences += list(filter(lambda x: x.name == "VP8", capabilities.codecs))
        preferences += list(filter(lambda x: x.name == "rtx", capabilities.codecs))
        transceiver = pc.getTransceivers()[1]
        transceiver.setCodecPreferences(preferences)

        try:
            step_start = time.perf_counter()
            await pc.setRemoteDescription(offer)
            logger.info('offer sessionid=%d set_remote=%.4fs', sessionid, time.perf_counter() - step_start)

            step_start = time.perf_counter()
            answer = await pc.createAnswer()
            logger.info('offer sessionid=%d create_answer=%.4fs', sessionid, time.perf_counter() - step_start)

            step_start = time.perf_counter()
            await pc.setLocalDescription(answer)
            logger.info(
                'offer sessionid=%d set_local=%.4fs total=%.4fs',
                sessionid,
                time.perf_counter() - step_start,
                time.perf_counter() - total_start,
            )

            return web.Response(
                content_type="application/json",
                text=json.dumps({
                    "sdp": pc.localDescription.sdp,
                    "type": pc.localDescription.type,
                    "sessionid": sessionid,
                }),
            )
        except BaseException:
            await pc.close()
            self.pcs.discard(pc)
            await release_current_session()
            raise

    def _build_ice_servers(self):
        """默认不配置外部 STUN，避免内网首连等待公网 ICE。"""
        ice_server = getattr(self.opt, "ice_server", "")
        if not ice_server:
            return []
        urls = [item.strip() for item in str(ice_server).split(",") if item.strip()]
        if not urls:
            return []
        return [RTCIceServer(urls=urls)]

    async def handle_rtcpush(self, push_url, sessionid):
        """RTCPush 模式：主动推流"""
        import aiohttp
        await session_manager.create_session({}, sessionid)
        avatar_session = session_manager.get_session(sessionid)

        pc = RTCPeerConnection()
        self.pcs.add(pc)

        @pc.on("connectionstatechange")
        async def on_connectionstatechange():
            logger.info("Connection state is %s", pc.connectionState)
            if pc.connectionState == "failed":
                await pc.close()
                self.pcs.discard(pc)

        from server.webrtc import HumanPlayer
        player = HumanPlayer(avatar_session)
        pc.addTrack(player.audio)
        pc.addTrack(player.video)

        await pc.setLocalDescription(await pc.createOffer())

        async with aiohttp.ClientSession() as session:
            async with session.post(push_url, data=pc.localDescription.sdp) as response:
                answer_sdp = await response.text()

        await pc.setRemoteDescription(
            RTCSessionDescription(sdp=answer_sdp, type='answer')
        )

    async def shutdown(self):
        """关闭所有 PeerConnection"""
        coros = [pc.close() for pc in self.pcs]
        await asyncio.gather(*coros)
        self.pcs.clear()

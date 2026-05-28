###############################################################################
#  全局会话管理器 (Session Manager)
###############################################################################

import asyncio
import random
from collections import deque
from typing import Deque, Dict, Optional, Tuple
from utils.logger import logger
from avatars.base_avatar import BaseAvatar

def _rand_session_id(n: int = 6) -> int:
    """生成 N 位随机 session ID"""
    return random.randint(10 ** (n - 1), 10 ** n - 1)

class SessionManager:
    """
    全局数字人会话管理器。
    
    统一管理 avatar_sessions 生命周期，并在脱离 WebRTC 时依然保持服务可用。
    """
    _instance = None
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, "initialized"):
            self.sessions: Dict[int, BaseAvatar] = {}
            self.pooled_sessions = set()
            self.busy_sessions = set()
            self.idle_sessions: Deque[int] = deque()
            self.build_session_fn = None
            self.default_avatar_id = None
            self.pool_enabled = False
            self.initialized = True

    def init_builder(self, build_session_fn, default_avatar_id: str = None):
        """配置用于构建 avatar_session 的工厂函数"""
        self.build_session_fn = build_session_fn
        self.default_avatar_id = default_avatar_id
        
    def get_session(self, sessionid: int) -> Optional[BaseAvatar]:
        """获取已存活的会话"""
        return self.sessions.get(sessionid)

    def has_session(self, sessionid: int) -> bool:
        """检查会话是否存在"""
        return sessionid in self.sessions and self.sessions[sessionid] is not None
        
    def _new_session_id(self) -> int:
        sessionid = _rand_session_id()
        while sessionid in self.sessions:
            sessionid = _rand_session_id()
        return sessionid

    def _is_default_pool_request(self, params: dict) -> bool:
        """只有默认形象/默认音色/默认动作配置才进入池，避免复用时串配置。"""
        avatar = params.get("avatar")
        if avatar and avatar != self.default_avatar_id:
            return False
        return not any(params.get(key) for key in ("refaudio", "reftext", "custom_config"))

    def warm_pool(self, size: int):
        """同步预热默认 session 池，并启动常驻渲染链路。"""
        if self.build_session_fn is None:
            raise Exception("SessionManager builder not initialized")
        if size <= 0:
            return

        for _ in range(size):
            sessionid = self._new_session_id()
            logger.info('Prewarming pooled sessionid=%d', sessionid)
            avatar_session = self.build_session_fn(sessionid, {})
            avatar_session.start_render()
            self.sessions[sessionid] = avatar_session
            self.pooled_sessions.add(sessionid)
            self.idle_sessions.append(sessionid)
        self.pool_enabled = len(self.pooled_sessions) > 0
        logger.info('Session pool ready, size=%d', len(self.idle_sessions))

    async def acquire_session(self, params: dict) -> Tuple[int, bool]:
        """获取会话；默认请求优先复用池化 session。"""
        if self._is_default_pool_request(params) and self.idle_sessions:
            sessionid = self.idle_sessions.popleft()
            self.busy_sessions.add(sessionid)
            avatar_session = self.sessions[sessionid]
            avatar_session.reset_for_reuse()
            avatar_session.start_render()
            logger.info('Acquired pooled sessionid=%d, idle=%d', sessionid, len(self.idle_sessions))
            return sessionid, True
        if self.pool_enabled and self._is_default_pool_request(params):
            raise Exception("reach max session")
        sessionid = await self.create_session(params)
        avatar_session = self.get_session(sessionid)
        if avatar_session is not None:
            avatar_session.start_render()
        return sessionid, False

    def release_session(self, sessionid: int):
        """连接关闭后释放会话；池化 session 归还池，动态 session 销毁。"""
        if sessionid in self.pooled_sessions:
            avatar_session = self.sessions.get(sessionid)
            if avatar_session is not None:
                avatar_session.reset_for_reuse()
            self.busy_sessions.discard(sessionid)
            if sessionid not in self.idle_sessions:
                self.idle_sessions.append(sessionid)
            logger.info('Released pooled sessionid=%d, idle=%d', sessionid, len(self.idle_sessions))
            return
        self.remove_session(sessionid)

    async def create_session(self, params: dict, sessionid: int = None) -> int:
        """
        在异步环境中创建一个新会话
        如果 sessionid 为 None，则自动生成。
        """
        if self.build_session_fn is None:
            raise Exception("SessionManager builder not initialized")
            
        if sessionid is None:
            sessionid = self._new_session_id()
            
        logger.info('Creating sessionid=%d, current session num=%d', sessionid, len(self.sessions))
        # 预先占位防止重复
        self.sessions[sessionid] = None

        # 在线程池中构建 session（加载模型非常耗时）
        build_future = asyncio.get_event_loop().run_in_executor(
            None, self.build_session_fn, sessionid, params
        )
        try:
            avatar_session = await build_future
        except BaseException:
            if self.sessions.get(sessionid) is None:
                self.sessions.pop(sessionid, None)
            raise
        self.sessions[sessionid] = avatar_session
        return sessionid
        
    def add_session(self, sessionid: int, avatar_session: BaseAvatar):
        """同步添加静态或外部管理的会话（供非服务端入口调用）"""
        self.sessions[sessionid] = avatar_session
        
    def remove_session(self, sessionid: int):
        """销毁会话资源"""
        if sessionid in self.sessions:
            logger.info(f"Removing session {sessionid}")
            avatar_session = self.sessions.pop(sessionid, None)
            self.pooled_sessions.discard(sessionid)
            self.busy_sessions.discard(sessionid)
            try:
                self.idle_sessions.remove(sessionid)
            except ValueError:
                pass
            if avatar_session is not None and hasattr(avatar_session, "stop_render"):
                avatar_session.stop_render()

    def shutdown(self):
        """服务关闭时停止所有常驻 session。"""
        for sessionid in list(self.sessions.keys()):
            self.remove_session(sessionid)

# 单例抛出
session_manager = SessionManager()

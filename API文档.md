# LiveTalking API 接口文档

## 1. 接口概述

LiveTalking 提供了一系列 API 接口，用于控制数字人会话、音频处理、录制管理等功能。所有接口均采用 HTTP POST 方法，返回 JSON 格式数据。

## 2. 基础响应格式

所有 API 接口返回统一的 JSON 格式：

### 成功响应

```json
{
  "code": 0,
  "msg": "ok",
  "data": {...} // 可选，根据接口返回具体数据
}
```

### 错误响应

```json
{
  "code": -1,
  "msg": "错误信息"
}
```

## 3. 接口详情

### 3.1 WebRTC 连接建立接口

#### 接口 URL

`/offer`

#### 方法

POST

#### 功能描述

处理 WebRTC offer 信令，建立 WebRTC 连接并返回 answer 信令。

默认情况下，服务启动时会预热默认数字人 session 池，并让渲染链路常驻；`/offer` 如果没有传入自定义形象、音色或动作配置，会优先复用空闲 session，从而减少首连等待时间。

后端 ICE 默认内网优先，不配置外部 STUN。需要公网穿透时，可通过启动参数 `--ice_server` 指定 STUN/TURN 服务。

#### 请求参数

| 参数名            | 类型     | 必填 | 描述                      |
| -------------- | ------ | -- | ----------------------- |
| sdp            | string | 是  | WebRTC offer 的 SDP 信息   |
| type           | string | 是  | WebRTC 信令类型，固定为 "offer" |
| avatar         | string | 否  | 数字人 ID，不指定则使用默认数字人      |
| refaudio       | string | 否  | 参考音频文件路径，用于设置音色         |
| reftext        | string | 否  | 参考文本，配合 refaudio 使用     |
| custom\_config | string | 否  | 动作编排配置，JSON 格式字符串       |

**说明：**

- 不传 `avatar/refaudio/reftext/custom_config` 时，会优先复用 session 池中的默认会话。
- 传入 `avatar/refaudio/reftext/custom_config` 任一自定义参数时，会按需创建独立会话，避免复用默认池导致配置串用。
- 当 session 池已满且没有空闲默认会话时，会返回错误信息 `reach max session`。
- 当 `/offer` 处理超过 `--offer_timeout` 配置时间时，会返回错误信息 `offer timeout`。

#### 响应格式

```json
{
  "sdp": "WebRTC answer 的 SDP 信息",
  "type": "answer",
  "sessionid": 123456
}
```

#### 示例

请求方式：post
请求url：<http://localhost:8000/offer>
请求参数：

```json
{
  "sdp": "v=0\no=- 12345 12345 IN IP4 127.0.0.1\ns=...",
  "type": "offer",
  "avatar": "wav2lip256_avatar1",
  "refaudio": "path/to/reference/audio.wav",
  "reftext": "参考文本内容",
  "custom_config": "{\"key\": \"value\"}"
}
```

### 3.2 文本输入接口

#### 接口 URL

`/human`

#### 方法

POST

#### 功能描述

发送文本到数字人，支持 echo（直接重复）和 chat（LLM 回复）模式。

#### 请求参数

| 参数名       | 类型     | 必填 | 描述                                    |
| --------- | ------ | -- | ------------------------------------- |
| sessionid | int    | 否  | 会话 ID，默认为 0                           |
| type      | string | 是  | 消息类型，可选值："echo"（直接重复）或 "chat"（LLM 回复） |
| text      | string | 是  | 输入文本内容                                |
| interrupt | bool   | 否  | 是否打断当前说话，默认为 false                    |
| tts       | object | 否  | TTS 参数，包含 voice（音色）、emotion（情感）等      |

#### 响应格式

```json
{
  "code": 0,
  "msg": "ok"
}
```

#### 示例

**Echo 模式**
请求方式：post
请求url：<http://localhost:8000/human>
请求参数：

```json
{
  "sessionid": 123456,
  "type": "echo",
  "text": "你好，我是数字人"
}
```

**Chat 模式**
请求方式：post
请求url：<http://localhost:8000/human>
请求参数：

```json
{
  "sessionid": 123456,
  "type": "chat",
  "text": "你好，你是谁？"
}
```

### 3.3 音频上传接口

#### 接口 URL

`/humanaudio`

#### 方法

POST

#### 功能描述

上传音频文件到数字人，数字人将播放该音频。

#### 请求参数

| 参数名       | 类型   | 必填 | 描述                  |
| --------- | ---- | -- | ------------------- |
| sessionid | int  | 否  | 会话 ID，默认为 0         |
| file      | file | 是  | 音频文件，支持 WAV、MP3 等格式 |

#### 响应格式

```json
{
  "code": 0,
  "msg": "ok"
}
```

#### 示例

请求方式：post
请求url：<http://localhost:8000/humanaudio>
请求参数：

- sessionid: 123456 (可选)
- file: 音频文件 (必填)

**注意：此接口需要使用表单数据格式上传文件，不支持 JSON 格式**

### 3.4 设置自定义状态接口

#### 接口 URL

`/set_audiotype`

#### 方法

POST

#### 功能描述

设置数字人的自定义状态，用于动作编排。

#### 请求参数

| 参数名       | 类型     | 必填 | 描述          |
| --------- | ------ | -- | ----------- |
| sessionid | int    | 否  | 会话 ID，默认为 0 |
| audiotype | string | 是  | 自定义状态类型     |

#### 响应格式

```json
{
  "code": 0,
  "msg": "ok"
}
```

#### 示例

请求方式：post
请求url：<http://localhost:8000/set_audiotype>
请求参数：

```json
{
  "sessionid": 123456,
  "audiotype": "happy"
}
```

### 3.5 录制控制接口

#### 接口 URL

`/record`

#### 方法

POST

#### 功能描述

控制数字人会话的录制功能，支持开始和结束录制。

#### 请求参数

| 参数名       | 类型     | 必填 | 描述                                                  |
| --------- | ------ | -- | --------------------------------------------------- |
| sessionid | int    | 否  | 会话 ID，默认为 0                                         |
| type      | string | 是  | 录制类型，可选值："start\_record"（开始录制）或 "end\_record"（结束录制） |

#### 响应格式

```json
{
  "code": 0,
  "msg": "ok"
}
```

#### 示例

**开始录制**
请求方式：post
请求url：<http://localhost:8000/record>
请求参数：

```json
{
  "sessionid": 123456,
  "type": "start_record"
}
```

**结束录制**
请求方式：post
请求url：<http://localhost:8000/record>
请求参数：

```json
{
  "sessionid": 123456,
  "type": "end_record"
}
```

### 3.6 打断当前说话接口

#### 接口 URL

`/interrupt_talk`

#### 方法

POST

#### 功能描述

打断数字人当前的说话。

#### 请求参数

| 参数名       | 类型  | 必填 | 描述          |
| --------- | --- | -- | ----------- |
| sessionid | int | 否  | 会话 ID，默认为 0 |

#### 响应格式

```json
{
  "code": 0,
  "msg": "ok"
}
```

#### 示例

请求方式：post
请求url：<http://localhost:8000/interrupt_talk>
请求参数：

```json
{
  "sessionid": 123456
}
```

### 3.7 查询是否正在说话接口

#### 接口 URL

`/is_speaking`

#### 方法

POST

#### 功能描述

查询数字人是否正在说话。

#### 请求参数

| 参数名       | 类型  | 必填 | 描述          |
| --------- | --- | -- | ----------- |
| sessionid | int | 否  | 会话 ID，默认为 0 |

#### 响应格式

```json
{
  "code": 0,
  "msg": "ok",
  "data": true // true 表示正在说话，false 表示未在说话
}
```

#### 示例

请求方式：post
请求url：<http://localhost:8000/is_speaking>
请求参数：

```json
{
  "sessionid": 123456
}
```

### 3.8 播报状态同步接口

#### 接口 URL

`/speech_state`

#### 方法

POST

#### 功能描述

查询指定 `sessionid` 当前数字人播报状态，供前端轮询控制字幕气泡。

该接口用于补充 `/is_speaking` 的布尔能力，额外返回当前播报文本、显示进度和状态机信息。

#### 请求参数

| 参数名    | 类型 | 必填 | 描述                |
| --------- | ---- | ---- | ------------------- |
| sessionid | int  | 否   | 会话 ID，默认值为 0 |

#### 响应格式

```json
{
  "code": 0,
  "msg": "ok",
  "data": {
    "sessionid": 123456,
    "utterance_id": "8ec83fa71af64a2987d9d8af64bac453",
    "status": "queued",
    "is_speaking": false,
    "full_text": "欢迎使用 LiveTalking",
    "visible_text": "",
    "char_index": 0,
    "started_at": null,
    "ended_at": null,
    "updated_at": 1710000000.123
  }
}
```

#### 字段说明

| 字段名       | 类型   | 说明                                                        |
| ------------ | ------ | ----------------------------------------------------------- |
| sessionid    | int    | 当前会话 ID                                                 |
| utterance_id | string | 当前播报任务 ID，没有播报任务时为 `null`                    |
| status       | string | 播报状态，取值：`idle` / `queued` / `speaking` / `finished` |
| is_speaking  | bool   | 是否正在真实播报音频                                        |
| full_text    | string | 当前这次播报的完整文本                                      |
| visible_text | string | 当前前端应该直接显示的文本                                  |
| char_index   | int    | 当前已播报到的字符位置                                      |
| started_at   | float  | 本次播报开始时间戳，未开始时为 `null`                       |
| ended_at     | float  | 本次播报结束时间戳，未结束时为 `null`                       |
| updated_at   | float  | 本次状态最近更新时间戳                                      |

#### 状态说明

- `idle`：当前没有播报任务，前端应隐藏气泡
- `queued`：已收到文本，但尚未真正开始播报
- `speaking`：正在播报，前端应显示气泡，文本直接使用 `visible_text`
- `finished`：本次播报刚结束，结果会短暂保留，随后自动回到 `idle`

#### interrupt_talk 行为

调用 `/interrupt_talk` 后：

- 当前 session 的 `speech_state` 会立即结束
- 前端后续轮询不应再看到旧的 `speaking` 状态卡住
- 如果播报尚未开始，状态会直接回到 `idle`
- 如果已播报一部分，状态会进入短暂 `finished`，保留当时的 `visible_text`

#### 说明

当前版本的 `visible_text / char_index` 是基于后端真实音频 chunk 播放推进的后端同步结果，不需要前端自行做打字机估算。

如果当前 TTS 引擎没有稳定的字级时间点，则该进度属于“基于真实播放的近似逐字推进”，不是外部 TTS 官方字级时间戳。

#### 示例

请求方式：post
请求url：`http://localhost:8000/speech_state`
请求参数：

```json
{
  "sessionid": 123456
}
```

#### 前端接入建议

1. 前端先调用业务聊天接口，拿到 AI 完整回复文本
2. 再调用 `/human` 让数字人播报
3. 随后每 `100~200ms` 轮询一次 `/speech_state`
4. 当 `status` 为 `queued` 或 `speaking` 时显示气泡
5. 气泡文案直接使用 `visible_text`
6. 当 `status` 为 `finished` 时短暂停留后隐藏
7. 当 `status` 为 `idle` 时隐藏
8. 前端不再自行估算打字机速度

<br />

## 4. 会话管理

### 4.1 会话创建

会话可以通过以下两种方式创建：

1. **通过 WebRTC 连接**：调用 `/offer` 接口时，系统会分配会话并返回 sessionid。默认请求会优先复用启动时预热的 session 池；带自定义参数的请求会按需创建独立会话。
2. **通过配置文件**：在启动服务时，可以通过配置文件指定默认会话。

### 4.2 会话销毁

- WebRTC 连接断开时，池化会话会归还 session 池并重置播报状态，供后续连接复用。
- 非池化会话（例如带自定义 `avatar/refaudio/reftext/custom_config` 的连接）会自动销毁。
- 服务重启时，所有会话会被销毁。

## 5. 错误码说明

| 错误码 | 描述                   |
| --- | -------------------- |
| -1  | 通用错误，具体错误信息在 msg 字段中 |
| 其他  | 特定接口的自定义错误码          |

## 6. 注意事项

1. 所有接口均需要在服务启动后调用。
2. 对于需要 sessionid 的接口，WebRTC 模式下建议使用 `/offer` 返回的 `sessionid`。
3. 音频文件大小限制为 100MB。
4. WebRTC 连接需要在支持 WebRTC 的浏览器中使用。
5. 默认 `--ice_server ""` 适合同机或内网访问；如果前端需要公网访问，请配置可用的 STUN/TURN 服务。

## 7. 部署与配置

### 7.1 启动服务

```bash
python app.py --model wav2lip --avatar_id wav2lip256_avatar1 --listenport 8010 --ice_server "" --offer_timeout 10 --session_pool 1 --session_pool_size 1
```

### 7.2 主要配置参数

| 参数名            | 描述                                      | 默认值                 |
| -------------- | --------------------------------------- | ------------------- |
| --model        | 数字人模型，可选值：musetalk、wav2lip、ultralight   | wav2lip             |
| --avatar\_id   | 数字人 ID                                  | wav2lip256\_avatar1 |
| --listenport   | 服务监听端口                                  | 8010                |
| --transport    | 传输方式，可选值：webrtc、rtmp、virtualcam、rtcpush | webrtc              |
| --max\_session | 最大会话数                                   | 1                   |
| --ice\_server | WebRTC STUN/TURN 服务地址，空字符串表示内网优先 | 空字符串            |
| --offer\_timeout | `/offer` 建连处理超时时间，单位秒              | 10                  |
| --session\_pool | 是否开启默认 session 池，1 开启、0 关闭         | 1                   |
| --session\_pool\_size | 默认 session 池预热数量，0 表示使用 max_session | 0                   |

### 7.3 启动脚本

项目根目录提供两个 Windows 启动脚本：

```bat
start-male.bat
start-famale.bat
```

脚本已默认带上 `/offer` 首连优化参数：

```bat
--ice_server "" --offer_timeout 10 --session_pool 1 --session_pool_size 1
```

## 8. 示例应用

### 8.1 基本使用流程

1. 启动服务
2. 建立 WebRTC 连接（调用 `/offer` 接口）
3. 发送文本或音频到数字人（调用 `/human` 或 `/humanaudio` 接口）
4. 控制数字人行为（调用 `/set_audiotype`、`/record` 等接口）
5. 断开 WebRTC 连接

### 8.2 前端集成

服务提供了以下前端页面：

- `webrtcapi.html`：WebRTC API 测试页面
- `dashboard.html`：WebRTC 集成前端（推荐）
- `rtmpapi.html`：RTMP 模式测试页面
- `rtcpushapi.html`：RTCPush 模式测试页面

访问地址：`http://<serverip>:<port>/<pagename>`



<br />

数字人训练

```shellscript
cd {项目目录}
set PYTHONPATH={项目路径}
python avatars/wav2lip/genavatar.py --video_path {训练视频路径} --avatar_id {训练出来的项目目录}
```

<br />

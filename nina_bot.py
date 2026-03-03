#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nina QQ机器人主程序 - 功能增强版
支持戳一戳回应、语音消息处理、智能缓存管理等
"""

import asyncio
import json
import logging
import websockets
import aiohttp
import os
import re
import random
import hashlib
import uuid
import time
from datetime import datetime, timedelta
from config.bot_config import *
from cozepy import AsyncCoze, AsyncTokenAuth, COZE_CN_BASE_URL as _COZE_CN_BASE_URL
from screenshot_detector import ScreenshotDetector


class NinaBot:
    def __init__(self):
        self.setup_logging()
        self.last_exit_reason = None
        self.ws = None
        self.session = None
        self.running = False
        self.message_cache = {}
        self.voice_cache = {}  # 语音消息缓存
        self.image_cache = {}  # 图片消息缓存
        self.file_cache = {}  # 文件消息缓存
        self.video_cache = {}  # 新增：视频消息缓存
        self.user_interaction_stats = {}  # 用户交互统计
        self.last_cache_cleanup = datetime.now()
        self._admin_group_cache = {"members": set(), "time": datetime.min}
        self._admin_group_cache_ttl = 300  # 秒（5分钟）
        self._pending_kicks = {}
        self.poke_responses = [
            "嘿！不要戳我啦 (｡◕‿◕｡)",
            "诶？为什么要戳我呢~ (⁄ ⁄•⁄ω⁄•⁄ ⁄)",
            "咿呀~ 被戳到了！ (＞︿＜)",
            "戳戳戳，我也要戳回去！ ಠ_ಠ",
            "哎呀~ 人家的脸红红的了... (⸝⸝⸝╸▵╺╺⸝⸝⸝)",
            "不许戳！再戳要生气了哦~ ヽ(｀Д´)ﾉ",
            "嘻嘻，戳得我好痒~ (/∇＼*)",
            "唔... 你的手指好凉呀~ (◍•ᴗ•◍)",
            "哇！吓我一跳！ Σ(っ °Д °;)っ",
            "戳戳戳，小心我反击哦~ (╯▔皿▔)╯",
            "诶嘿~ 被发现了！ (´∀｀)♡",
            "别闹啦，人家会害羞的~ (*/ω＼*)",
            "你这个坏蛋！戳完就跑是不行的！ (｀へ´)",
            "呜呜~ 好突然的戳戳... (´；ω；`)",
            "哈哈，戳我干嘛呀~ ＼(^o^)／",
            "嗯？有什么事情吗~ (｡♡‿♡｡)",
            "戳一下就够了嘛~ 人家会记住你的！ (◕‿◕)♡",
            "蛤？（乌萨奇音）",
            "喵喵喵喵喵喵喵！"
        ]

        # 晚安回复模板
        self.goodnight_responses = [
            "好哒~我来帮你关闭聊天模式，明早再聊哦！💤",
            "收到！让我帮你进入安静模式，做个好梦~ 🌙",
            "明白！我来给你开启免打扰时间，晚安~ ",
            "好的呢~给你开启睡眠保护模式！明天见~ ",
            "收到信号！现在开始静音时间，好好休息吧~ 😴",
            "遵命！帮你启动夜间静音模式~ 晚安~ ",
            "好好休息哦！明天会是美好的一天~ "
        ]

        # 早安回复模板
        self.goodmorning_responses = [
            "早安！新的一天开始啦~ ☀️",
            "早上好！今天也要元气满满哦~ ",
            "哇！你起得好早呢~ 早安早安！",
            "早安！希望你今天心情美美哒~ ✨",
            "美好的一天从早安开始~ 早上好！",
            "早安！新鲜的一天，新鲜的心情~ ",
            "早上好呀！今天又是充满可能的一天~ "
        ]

        # 私聊回复模板
        self.private_responses = [
            "诶？你找我聊天呀~ 我更喜欢在群里和大家一起玩哦！",
            "嘿嘿，私聊我干嘛~ 去群里@我吧，那样更有趣！",
            "哇，神秘的私聊！不过我在群里更活跃哦~ (◕‿◕)",
            "私聊Nina发现！我在群聊里等你哦~ ",
            "悄悄话模式？我更喜欢群里的热闹气氛呢！"
        ]

        # ========== 初始化 Coze 异步客户端（用于 workflow 调用） ==========
        try:
            if COZE_API_TOKEN:
                self.coze = AsyncCoze(auth=AsyncTokenAuth(token=COZE_API_TOKEN), base_url=COZE_API_BASE)
                self.logger.info("Coze client 初始化完成")
            else:
                self.coze = None
                self.logger.warning("COZE_API_TOKEN 未设置，Coze 功能不可用")
        except Exception as e:
            self.coze = None
            self.logger.error(f"初始化 Coze 客户端失败: {e}")
        # ================================================================

        if SCREENSHOT_DETECTION["enabled"]:
            try:
                self.screenshot_detector = ScreenshotDetector(
                    SCREENSHOT_DETECTION["model_path"],
                    SCREENSHOT_DETECTION["confidence_threshold"]
                )
                self.logger.info("拍屏检测模块已启用")
            except Exception as e:
                self.logger.error(f"拍屏检测模块初始化失败: {e}")
                self.screenshot_detector = None
        else:
            self.screenshot_detector = None

    def setup_logging(self):
        """设置日志"""
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

        logging.basicConfig(
            level=getattr(logging, LOG_LEVEL),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(LOG_FILE, encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger('NinaBot')

        # ========== 单独的 API 日志（记录 ask 请求历史） ==========
        try:
            # 使用配置中的 API_LOG_FILE 路径
            api_log_path = API_LOG_FILE if 'API_LOG_FILE' in globals() else "/www/wwwroot/bot-nina/api_calls.log"
            os.makedirs(os.path.dirname(api_log_path), exist_ok=True)
            self.api_logger = logging.getLogger("NinaBot.API")
            self.api_logger.setLevel(logging.INFO)
            # 避免重复添加 handler（重启/多次调用时）
            if not any(isinstance(h, logging.FileHandler) and getattr(h, "baseFilename", "") == os.path.abspath(
                    api_log_path) for h in self.api_logger.handlers):
                api_handler = logging.FileHandler(api_log_path, encoding='utf-8')
                api_handler.setFormatter(logging.Formatter("%(asctime)s - %(message)s"))
                self.api_logger.addHandler(api_handler)
        except Exception as e:
            # 若创建 API 日志失败，记录到主 logger（不阻塞主流程）
            self.logger.warning(f"初始化 API 日志失败: {e}")
            self.api_logger = None
        # ===========================================================

    async def connect_websocket(self):
        """连接WebSocket"""
        max_retries = 5
        retry_count = 0

        while retry_count < max_retries:
            try:
                self.ws = await websockets.connect(NAPCAT_WS_URL)
                self.logger.info("WebSocket连接成功")
                return True
            except Exception as e:
                retry_count += 1
                self.logger.error(f"WebSocket连接失败 (尝试 {retry_count}/{max_retries}): {e}")
                if retry_count < max_retries:
                    await asyncio.sleep(5)

        return False

    async def send_http_request(self, endpoint, data, retries=3):
        """发送HTTP请求"""
        for attempt in range(retries):
            try:
                timeout = aiohttp.ClientTimeout(total=15)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.post(
                            f"{NAPCAT_HTTP_URL}/{endpoint}",
                            json=data,
                            headers={'Content-Type': 'application/json'}
                    ) as response:
                        result = await response.json()
                        self.logger.debug(f"HTTP请求成功: {endpoint}")
                        return result
            except Exception as e:
                self.logger.warning(f"HTTP请求失败 (尝试 {attempt + 1}/{retries}): {endpoint} -> {e}")
                if attempt < retries - 1:
                    await asyncio.sleep(1)

        self.logger.error(f"HTTP请求最终失败: {endpoint}")
        return None

    def parse_message(self, message_data):
        """
        解析 NapCat 的 message-chain:
        - 如果消息链中包含 media，会返回 (message_text, voice_info, image_info, file_info, video_info)
          其中各 *_info 是原始段里的 data（可能是 file id 或 dict）
        - 否则返回解析好的字符串（与原来兼容）
        """
        voice_info = None
        image_info = None
        file_info = None
        video_info = None

        if isinstance(message_data, str):
            return message_data

        if isinstance(message_data, list):
            parts = []
            for seg in message_data:
                if isinstance(seg, dict):
                    t = seg.get("type")
                    d = seg.get("data", {}) or {}
                    if t == "text":
                        parts.append(d.get("text", ""))
                    elif t == "at":
                        parts.append(f"[CQ:at,qq={d.get('qq', '')}]")
                    elif t == "image":
                        file_ref = d.get("file") or d.get("url") or ""
                        parts.append(f"[CQ:image,file={file_ref}]" if file_ref else "[图片]")
                        if not image_info:
                            image_info = d.copy() if isinstance(d, dict) else d
                    elif t == "record":
                        file_ref = d.get("file") or d.get("url") or ""
                        parts.append(f"[CQ:record,file={file_ref}]" if file_ref else "[语音]")
                        if not voice_info:
                            voice_info = d.copy() if isinstance(d, dict) else d
                    elif t == "video":
                        file_ref = d.get("file") or d.get("url") or ""
                        parts.append(f"[CQ:video,file={file_ref}]" if file_ref else "[视频]")
                        if not video_info:
                            video_info = d.copy() if isinstance(d, dict) else d
                    elif t == "face":
                        fid = d.get("id") or d.get("name") or ""
                        parts.append(f"[CQ:face,id={fid}]" if fid else "[表情]")
                    elif t == "file":
                        file_ref = d.get("file") or d.get("url") or ""
                        parts.append(f"[CQ:file,file={file_ref}]" if file_ref else "[文件]")
                        if not file_info:
                            file_info = d.copy() if isinstance(d, dict) else d
                    else:
                        parts.append(str(d.get("text", seg)))
                else:
                    parts.append(str(seg))

            message_text = "".join(parts)
            # 如果存在任一媒体信息，返回完整五元组
            if voice_info or image_info or file_info or video_info:
                return message_text, voice_info, image_info, file_info, video_info
            return message_text

        return str(message_data)

    def extract_clean_message(self, message):
        """提取@机器人后的纯文本消息"""
        clean_message = re.sub(rf'\[CQ:at,qq={BOT_QQ}]' , '', message)
        return clean_message.strip()

    async def get_group_admin_list(self, group_id):
        """获取群管理员列表"""
        data = {"group_id": group_id}
        result = await self.send_http_request("get_group_member_list", data)

        admins = []
        if result and result.get('retcode') == 0:
            members = result.get('data', [])
            for member in members:
                role = member.get('role', '')
                if role in ['owner', 'admin']:
                    admins.append(str(member.get('user_id', '')))

        return admins

    async def get_group_members(self, group_id, no_cache=True):
        """获取群全体成员（强制刷新时可传 no_cache=True）"""
        data = {"group_id": group_id}
        if no_cache:
            data["no_cache"] = True
        result = await self.send_http_request("get_group_member_list", data)
        if not result:
            return []
        if isinstance(result, dict) and result.get('retcode') == 0:
            return result.get('data', [])
        if isinstance(result, list):
            return result
        return []

    async def is_user_admin(self, group_id, user_id):
        """检查用户是否是群管理员"""
        data = {
            "group_id": group_id,
            "user_id": user_id
        }
        result = await self.send_http_request("get_group_member_info", data)

        if result and result.get('retcode') == 0:
            member_info = result.get('data', {})
            role = member_info.get('role', '')
            return role in ['owner', 'admin']
        return False

    async def send_poke(self, group_id, user_id):
        """发送戳一戳"""
        data = {
            "group_id": group_id,
            "user_id": user_id
        }
        result = await self.send_http_request("group_poke", data)
        if result and result.get('retcode') == 0:
            self.logger.info(f"戳一戳发送成功: 群{group_id} 用户{user_id}")
        else:
            self.logger.warning(f"戳一戳发送失败: {result}")
        return result

    async def send_message(self, group_id, message, user_id=None):
        """发送群消息，支持两种 message 形式：
           - 字符串（原有行为）
           - 列表（消息段数组，符合 NapCat send_group_msg OpenAPI）
        """
        data = {"group_id": group_id}

        # 如果 message 是列表，直接传数组给 API（媒体消息应以数组形式发送）
        if isinstance(message, list):
            msg_payload = message[:]  # copy
            # 如果需要 @ 某人，插入 at 段到最前面
            if user_id:
                at_seg = {"type": "at", "data": {"qq": str(user_id)}}
                msg_payload.insert(0, at_seg)
            data["message"] = msg_payload
        else:
            # 仍然兼容旧的字符串发送：如果传 user_id，则在文本前拼接 CQ:at
            if user_id:
                data["message"] = f"[CQ:at,qq={user_id}] {message}"
            else:
                data["message"] = message

        result = await self.send_http_request("send_group_msg", data)
        if result and result.get('retcode') == 0:
            self.logger.info(f"消息发送成功到群 {group_id}")
        else:
            self.logger.error(f"消息发送失败到群 {group_id}: {result}")
        return result

    async def send_private_message(self, user_id, message):
        """发送私聊消息"""
        data = {
            "user_id": user_id,
            "message": message
        }
        return await self.send_http_request("send_private_msg", data)

    async def get_group_member_info(self, group_id, user_id):
        """获取群成员信息"""
        data = {
            "group_id": group_id,
            "user_id": user_id
        }
        return await self.send_http_request("get_group_member_info", data)

    async def get_voice_record(self, file_id, out_format="mp3"):
        """
        获取语音文件信息（调用 /get_record）。
        返回标准化 dict: { "file","url","base64","file_size","file_name" } 或 None。
        """
        payloads = [{"file_id": file_id, "out_format": out_format}, {"file": file_id, "out_format": out_format}]
        for payload in payloads:
            try:
                result = await self.send_http_request("get_record", payload)
            except Exception as e:
                self.logger.debug(f"get_record http error with payload {payload}: {e}")
                result = None

            if not result:
                continue

            data = {}
            if isinstance(result, dict):
                data = result.get("data") or result
            if not isinstance(data, dict):
                continue

            file = data.get("file") or data.get("path") or None
            url = data.get("url") or data.get("file_url") or None
            base64 = data.get("base64") or None
            file_size = data.get("file_size") or data.get("size") or None
            file_name = data.get("file_name") or data.get("fileName") or None

            if file or url or base64:
                return {
                    "file": file,
                    "url": url,
                    "base64": base64,
                    "file_size": file_size,
                    "file_name": file_name,
                    "raw": data
                }
        return None

    async def get_image_info(self, file_id):
        """
        获取图片文件信息（调用 /get_image）。
        Accepts file_id or file. 返回标准化 dict:
        { "file": ..., "url": ..., "base64": ..., "file_size": ..., "file_name": ..., "raw": ... }
        并写 debug 日志以便查看 NapCat 的实际响应结构。
        """
        payloads = [{"file_id": file_id}, {"file": file_id}]
        for payload in payloads:
            try:
                result = await self.send_http_request("get_image", payload)
            except Exception as e:
                self.logger.debug(f"get_image http error with payload {payload}: {e}")
                result = None

            # 记录 NapCat 原始响应，便于调试
            self.logger.debug(f"get_image response for {file_id}: {result}")

            if not result:
                continue

            # 按 OpenAPI 结构解析：优先看 result["data"]
            data = {}
            if isinstance(result, dict):
                data = result.get("data") or result
            if not isinstance(data, dict):
                continue

            # 标准化常用字段（兼容多种命名）
            file_val = data.get("file") or data.get("path") or data.get("file_path") or None
            url = data.get("url") or data.get("file_url") or data.get("download_url") or None
            base64_val = data.get("base64") or data.get("b64") or None
            file_size = data.get("file_size") or data.get("size") or None
            file_name = data.get("file_name") or data.get("fileName") or None

            # 至少要有 file 或 url 或 base64 才认为有效
            if file_val or url or base64_val:
                return {
                    "file": file_val,
                    "url": url,
                    "base64": base64_val,
                    "file_size": file_size,
                    "file_name": file_name,
                    "raw": data
                }

        # 全部尝试失败
        return None

    async def get_file_info(self, file_id):
        """
        获取文件元信息（调用 /get_file）
        返回标准化 dict: { "file": ..., "url": ..., "file_size": ..., "file_name": ..., "raw": ... }
        """
        payloads = [{"file_id": file_id}, {"file": file_id}]
        for payload in payloads:
            try:
                result = await self.send_http_request("get_file", payload)
            except Exception as e:
                self.logger.debug(f"get_file http error with payload {payload}: {e}")
                result = None

            if not result:
                continue

            data = {}
            if isinstance(result, dict):
                data = result.get("data") or result
            if not isinstance(data, dict):
                continue

            file_val = data.get("file") or data.get("path") or data.get("file_path") or None
            url = data.get("url") or data.get("file_url") or data.get("download_url") or None
            file_size = data.get("file_size") or data.get("size") or None
            file_name = data.get("file_name") or data.get("fileName") or None

            if file_val or url:
                return {
                    "file": file_val,
                    "url": url,
                    "file_size": file_size,
                    "file_name": file_name,
                    "raw": data
                }

        return None

    def calculate_mute_duration(self):
        """计算禁言时长"""
        now = datetime.now()
        current_hour = now.hour

        if current_hour < MUTE_UNTIL_HOUR:
            # 当前是0-4点，禁言到当天5点
            target_time = now.replace(hour=MUTE_UNTIL_HOUR, minute=0, second=0, microsecond=0)
        else:
            # 当前是5-23点，禁言到下一天5点
            tomorrow = now + timedelta(days=1)
            target_time = tomorrow.replace(hour=MUTE_UNTIL_HOUR, minute=0, second=0, microsecond=0)

        duration = int((target_time - now).total_seconds())
        self.logger.info(
            f"计算禁言时长: 当前时间 {now.strftime('%H:%M:%S')}, 目标时间 {target_time.strftime('%m-%d %H:%M:%S')}, 时长 {duration}秒")
        return duration

    async def mute_user(self, group_id, user_id, duration=0):
        """禁言用户"""
        if duration == 0:
            mute_duration = 0
        else:
            mute_duration = self.calculate_mute_duration()

        data = {
            "group_id": group_id,
            "user_id": user_id,
            "duration": mute_duration
        }

        result = await self.send_http_request("set_group_ban", data)
        if result and result.get('retcode') == 0:
            if mute_duration > 0:
                end_time = datetime.now() + timedelta(seconds=mute_duration)
                self.logger.info(f"用户 {user_id} 在群 {group_id} 被禁言至 {end_time.strftime('%m-%d %H:%M:%S')}")
            else:
                self.logger.info(f"用户 {user_id} 在群 {group_id} 被解除禁言")
        return result

    def update_user_stats(self, user_id, action_type):
        """更新用户交互统计"""
        if user_id not in self.user_interaction_stats:
            self.user_interaction_stats[user_id] = {
                'messages': 0,
                'pokes': 0,
                'commands': 0,
                'last_interaction': datetime.now(),
                'total_interactions': 0
            }

        stats = self.user_interaction_stats[user_id]
        stats[action_type] += 1
        stats['total_interactions'] += 1
        stats['last_interaction'] = datetime.now()

    def is_group_allowed(self, group_id):
        """检查群组是否在白名单中"""
        if not ALLOWED_GROUPS:
            return True
        return str(group_id) in ALLOWED_GROUPS

    def should_auto_clean_cache(self):
        """检查是否需要自动清理缓存"""
        return (datetime.now() - self.last_cache_cleanup).total_seconds() > 3600  # 60分钟

    async def smart_cache_cleanup(self):
        """智能缓存清理"""
        current_time = datetime.now()

        # 清理消息缓存 (保留1小时内的消息)
        expired_messages = []
        for msg_id, msg_data in self.message_cache.items():
            if (current_time - msg_data["time"]).total_seconds() > 3600:
                expired_messages.append(msg_id)

        for msg_id in expired_messages:
            del self.message_cache[msg_id]

        # 清理语音缓存 (保留60分钟内的语音)
        expired_voices = []
        for voice_id, voice_data in self.voice_cache.items():
            if (current_time - voice_data["time"]).total_seconds() > 3600:
                expired_voices.append(voice_id)

        for voice_id in expired_voices:
            del self.voice_cache[voice_id]

        # 清理图片缓存 (保留60分钟内的图片)
        expired_images = []
        for image_id, image_data in self.image_cache.items():
            if (current_time - image_data["time"]).total_seconds() > 3600:
                expired_images.append(image_id)

        for image_id in expired_images:
            del self.image_cache[image_id]

        # 清理文件缓存 (保留60分钟内的文件)
        expired_files = []
        for file_id, file_data in self.file_cache.items():
            if (current_time - file_data["time"]).total_seconds() > 3600:
                expired_files.append(file_id)

        for file_id in expired_files:
            del self.file_cache[file_id]

        # 清理视频缓存 (保留60分钟内的视频)
        expired_videos = []
        for vid, vdata in self.video_cache.items():
            if (current_time - vdata["time"]).total_seconds() > 3600:
                expired_videos.append(vid)

        for vid in expired_videos:
            del self.video_cache[vid]

        # 清理用户统计 (保留7天内的数据)
        expired_users = []
        for user_id, stats in self.user_interaction_stats.items():
            if (current_time - stats["last_interaction"]).total_seconds() > 604800:  # 7天
                expired_users.append(user_id)

        for user_id in expired_users:
            del self.user_interaction_stats[user_id]

        self.last_cache_cleanup = current_time

        # 在日志输出中添加
        if expired_messages or expired_voices or expired_images or expired_users or expired_files or expired_videos:
            self.logger.info(
                f"缓存清理完成: 消息{len(expired_messages)}条, "
                f"语音{len(expired_voices)}条, 图片{len(expired_images)}条, "
                f"视频{len(expired_videos)}条, 文件{len(expired_files)}条, 用户{len(expired_users)}个")

    async def handle_message(self, message_data):
        """处理消息"""
        try:
            post_type = message_data.get("post_type")
            if post_type == "message":
                await self.handle_chat_message(message_data)
            elif post_type == "notice":
                await self.handle_notice(message_data)
            elif post_type == "request":
                await self.handle_request(message_data)

            # 定期清理缓存
            if self.should_auto_clean_cache():
                await self.smart_cache_cleanup()

        except Exception as e:
            self.logger.error(f"处理消息出错: {e}")

    async def check_screenshot(self, group_id, user_id, image_info):
        """检测并处理拍屏图片"""
        try:
            # 获取图片文件信息
            possible_id = None
            if isinstance(image_info, dict):
                possible_id = image_info.get("file") or image_info.get("file_id") or image_info.get("url")
            else:
                possible_id = str(image_info)

            if not possible_id:
                return

            # 获取图片详细信息
            file_meta = await self.get_image_info(possible_id)
            if not file_meta:
                return

            # 获取图片数据（优先使用URL，其次base64）
            image_data = file_meta.get("url") or file_meta.get("file")
            if not image_data and file_meta.get("base64"):
                image_data = f"base64://{file_meta['base64']}"

            if not image_data:
                return

            # 执行拍屏检测
            is_screenshot, confidence = await self.screenshot_detector.detect_screenshot(image_data)

            # 记录检测结果
            self.logger.info(f"群{group_id} 用户{user_id} 图片检测: 拍屏={is_screenshot}, 置信度={confidence:.3f}")

            # 如果检测到拍屏，发送警告
            if is_screenshot:
                warning_msg = SCREENSHOT_DETECTION["warning_message"]
                await self.send_message(group_id, warning_msg, user_id)

                # 记录到日志或数据库
                self.logger.warning(f"检测到拍屏行为: 群{group_id}, 用户{user_id}, 置信度{confidence:.3f}")

        except Exception as e:
            self.logger.error(f"拍屏检测处理错误: {e}")

    async def handle_chat_message(self, data):
        self._cleanup_expired_pending_kicks()

        """处理聊天消息"""
        message_type = data.get("message_type")
        user_id = data.get("user_id")
        raw_message = data.get("message", "")
        message_id = data.get("message_id")

        # 处理私聊消息
        if message_type == "private":
            # 如果是管理员私聊，不随机回复
            if str(user_id) != str(ADMIN_QQ):
                response = random.choice(self.private_responses)
                await self.send_private_message(user_id, response)
                self.logger.info(f"回复私聊用户 {user_id}: {response}")
            return

        if message_type != "group":
            return

        group_id = data.get("group_id")

        # 解析消息内容
        parse_result = self.parse_message(raw_message)
        voice_info = None
        image_info = None
        file_info = None
        video_info = None

        # 兼容：parse_message 可能返回 str、(msg,voice,image) 或 (msg,voice,image,file,video)
        if isinstance(parse_result, tuple):
            if len(parse_result) == 3:
                message, voice_info, image_info = parse_result
            elif len(parse_result) >= 5:
                message, voice_info, image_info, file_info, video_info = parse_result[:5]
            else:
                # 保险起见：取第一个为文本
                message = parse_result[0]
        else:
            message = parse_result

        # 检查群组白名单
        if not self.is_group_allowed(group_id):
            return

        # 如果有语音/图片标识，尝试异步向 NapCat 请求文件详情并缓存（非阻塞失败处理）
        # 语音
        if voice_info:
            # voice_info 可能是 dict 或直接为 file id 字符串
            possible_id = None
            if isinstance(voice_info, dict):
                possible_id = voice_info.get("file") or voice_info.get("file_id") or voice_info.get(
                    "url") or voice_info.get("id")
            else:
                possible_id = str(voice_info)

            voice_hash = hashlib.md5(f"{group_id}_{user_id}_{message_id}".encode()).hexdigest()
            cached = {
                "group_id": group_id,
                "user_id": user_id,
                "message_id": message_id,
                "voice_info": voice_info,
                "time": datetime.now()
            }

            if possible_id:
                try:
                    file_meta = await self.get_voice_record(possible_id)
                    if file_meta:
                        cached["file_meta"] = file_meta
                except Exception as e:
                    self.logger.debug(f"获取语音元信息失败: {e}")

            self.voice_cache[voice_hash] = cached

        # 图片
        if image_info:
            possible_id = None
            if isinstance(image_info, dict):
                possible_id = image_info.get("file") or image_info.get("file_id") or image_info.get(
                    "url") or image_info.get("id")
            else:
                possible_id = str(image_info)

            image_hash = hashlib.md5(f"{group_id}_{user_id}_{message_id}".encode()).hexdigest()
            cached = {
                "group_id": group_id,
                "user_id": user_id,
                "message_id": message_id,
                "image_info": image_info,
                "time": datetime.now()
            }

            if possible_id:
                try:
                    file_meta = await self.get_image_info(possible_id)
                    if file_meta:
                        cached["file_meta"] = file_meta
                except Exception as e:
                    self.logger.debug(f"获取图片元信息失败: {e}")

            self.image_cache[image_hash] = cached

            # 在图片缓存处理后添加拍屏检测
            if image_info and self.screenshot_detector and str(group_id) in SCREENSHOT_DETECTION["target_groups"]:
                # 异步检测拍屏
                asyncio.create_task(self.check_screenshot(group_id, user_id, image_info))

        # 文件（document）
        if file_info:
            possible_id = None
            if isinstance(file_info, dict):
                possible_id = file_info.get("file") or file_info.get("file_id") or file_info.get(
                    "url") or file_info.get("id")
            else:
                possible_id = str(file_info)

            file_hash = hashlib.md5(f"{group_id}_{user_id}_{message_id}_file".encode()).hexdigest()
            cached = {
                "group_id": group_id,
                "user_id": user_id,
                "message_id": message_id,
                "file_info": file_info,
                "time": datetime.now()
            }
            if possible_id:
                try:
                    file_meta = await self.get_file_info(possible_id)
                    if file_meta:
                        cached["file_meta"] = file_meta
                except Exception as e:
                    self.logger.debug(f"获取文件元信息失败: {e}")
            self.file_cache[file_hash] = cached

        # 视频
        if video_info:
            possible_id = None
            if isinstance(video_info, dict):
                possible_id = video_info.get("file") or video_info.get("file_id") or video_info.get(
                    "url") or video_info.get("id")
            else:
                possible_id = str(video_info)

            video_hash = hashlib.md5(f"{group_id}_{user_id}_{message_id}_video".encode()).hexdigest()
            cached = {
                "group_id": group_id,
                "user_id": user_id,
                "message_id": message_id,
                "video_info": video_info,
                "time": datetime.now()
            }
            if possible_id:
                try:
                    # NapCat 可能没有单独的 get_video API，先尝试 get_file；若你有 get_video 可以替换
                    file_meta = await self.get_file_info(possible_id)
                    if file_meta:
                        cached["file_meta"] = file_meta
                except Exception as e:
                    self.logger.debug(f"获取视频元信息失败: {e}")
            self.video_cache[video_hash] = cached

        # 缓存消息用于撤回复读 — 同时保存 attachments 以便撤回恢复时发送媒体
        attachments = {}
        # 关联刚存的缓存（按 message_id 查找）
        voice_match = next((v for v in self.voice_cache.values() if v.get("message_id") == message_id), None)
        image_match = next((v for v in self.image_cache.values() if v.get("message_id") == message_id), None)
        file_match = next((v for v in self.file_cache.values() if v.get("message_id") == message_id), None)
        video_match = next((v for v in self.video_cache.values() if v.get("message_id") == message_id), None)

        if voice_match:
            attachments["voice"] = voice_match
        if image_match:
            attachments["image"] = image_match
        if file_match:
            attachments["file"] = file_match
        if video_match:
            attachments["video"] = video_match

        self.message_cache[message_id] = {
            "group_id": group_id,
            "user_id": user_id,
            "message": message,
            "raw_message": raw_message,
            "attachments": attachments,
            "time": datetime.now()
        }

        # 更新用户统计
        self.update_user_stats(user_id, 'messages')

        self.logger.info(f"收到群消息 [{group_id}] 用户 {user_id}: {message}")

        # 检查是否@了机器人
        if f"[CQ:at,qq={BOT_QQ}]" in message:
            clean_message = self.extract_clean_message(message)
            self.logger.info(f"收到@消息，纯文本内容: '{clean_message}'")

            # 更新命令统计
            self.update_user_stats(user_id, 'commands')

            # detail功能（需要权限验证）
            if clean_message.lower().strip() == "detail":
                self.logger.info(f"执行detail功能，用户: {user_id}")

                # 检查用户是否在管理员群中（使用已有的缓存机制）
                try:
                    admin_members = await self.get_admin_group_members_set()
                    if str(user_id) not in admin_members:
                        await self.send_message(group_id, "❌ 权限不足。", user_id)
                        return
                except Exception as e:
                    self.logger.debug(f"检查管理员群权限时出错: {e}")
                    await self.send_message(group_id, "❌ 权限不足。", user_id)
                    return

                # 权限验证通过，执行detail检查
                try:
                    await self.check_group_detail(group_id)
                except Exception as e:
                    self.logger.error(f"执行detail检查时出错: {e}")
                    await self.send_message(group_id, "执行detail检查时出现错误，请稍后重试", user_id)
                return

            # 在 detail 命令处理之后,kick 命令之前添加
            # 处理 confirmKick
            if clean_message.startswith("confirmKick "):
                token = clean_message[12:].strip()
                pending = self._pop_pending_kick(token)
                if not pending:
                    await self.send_message(group_id, "确认令牌无效或已过期", user_id)
                    return

                if str(pending["requester"]) != str(user_id):
                    await self.send_message(group_id, "只有发起者可以确认", user_id)
                    return

                # 执行踢人
                violators = pending["violators"]
                for vid in violators.keys():
                    try:
                        await self.send_http_request("set_group_kick", {
                            "group_id": group_id,
                            "user_id": int(vid)
                        })
                    except Exception as e:
                        self.logger.error(f"踢人失败 {vid}: {e}")

                await self.send_message(group_id, f"已执行踢人操作,共 {len(violators)} 人")
                return

            # 处理 cancelKick
            if clean_message.startswith("cancelKick "):
                token = clean_message[11:].strip()
                pending = self._pop_pending_kick(token)
                if pending and str(pending["requester"]) == str(user_id):
                    await self.send_message(group_id, "已取消踢人操作", user_id)
                else:
                    await self.send_message(group_id, "取消令牌无效或已过期", user_id)
                return

            # ---------- kick 指令处理 ----------
            if clean_message.lower().strip() == "kick":
                self.logger.info(f"收到 kick 命令，发起者: {user_id} 群: {group_id}")

                # 仅允许：群主/群管理员/白名单用户 发起 kick
                try:
                    caller_is_admin = await self.is_user_admin(group_id, user_id)
                except Exception as e:
                    self.logger.debug(f"is_user_admin 出错(判定发起人权限): {e}")
                    caller_is_admin = False

                # 白名单（在 config 中定义 KICK_ALLOWED_USER = ["qq1", "qq2"...]）
                caller_in_whitelist = str(user_id) in (
                    KICK_ALLOWED_USER if 'KICK_ALLOWED_USER' in globals() else [])

                if not (caller_is_admin or caller_in_whitelist):
                    await self.send_message(group_id, "❌权限不足。", user_id)
                    return

                # 检查 Nina是否有群管理员/群主权限
                try:
                    bot_is_admin = await self.is_user_admin(group_id, BOT_QQ)
                except Exception as e:
                    self.logger.debug(f"is_user_admin 出错(判定机器人权限): {e}")
                    bot_is_admin = False

                if not bot_is_admin:
                    await self.send_message(group_id, "Nina无管理员权限。", user_id)
                    return

                # --- 仅在支持 detail 或 cards 的群里允许继续执行 kick ---
                supports_detail = str(group_id) in (
                    DETAIL_GROUP_MAPPING if 'DETAIL_GROUP_MAPPING' in globals() else {})
                supports_cards = False
                if 'CHECK_GROUPS' in globals():
                    try:
                        supports_cards = str(group_id) in CHECK_GROUPS
                    except Exception:
                        supports_cards = False

                if not (supports_detail or supports_cards):
                    await self.send_message(group_id, "此群不支持 detail/cards，无法执行 kick。")
                    return

                # --- 调用现有检测（detail/cards） ---
                detail_violators = await self.collect_detail_violators(group_id)
                card_violators = await self.collect_nickname_violators(group_id)

                # 优先使用 detail 的结果（如无则 fallback 到 cards）
                violators = detail_violators if detail_violators else card_violators

                if not violators:
                    await self.send_message(group_id, "未检测到不合规成员或当前检测未返回违规名单，无法执行 kick。")
                    return

                # --- 生成 pending token 并要求发起者二次确认 ---
                token = self._add_pending_kick(group_id, user_id, violators)

                confirmation_msg = (
                    f"已检测到 {len(violators)} 位不合规成员。\n"
                    f"请确认是否执行踢人操作：\n"
                    f"@Nina并回复：`confirmKick {token}` 来确认执行，或回复 `cancelKick {token}` 取消。\n"
                    f"（该确认 {300 // 60} 分钟内有效）"
                )
                await self.send_message(group_id, confirmation_msg, user_id)
                return

            # ----------------- 新增 ask 功能 -----------------
            ask_text = None
            m = clean_message.strip()
            # 支持 "@Nina ask 内容" 或 "@Nina Ask 内容"
            if str(group_id) not in ASK_BAN_GROUP_ID:
                if m.lower().startswith("ask "):
                    ask_text = m[4:].strip()
                elif m.lower() == "ask":
                    # 用户只发了 "ask"，提示如何使用
                    await self.send_message(group_id, "今天在想些什么？", user_id)
                    return

                if ask_text:
                    # 先发“思考中”提示（不 @ 人）
                    await self.send_message(group_id, "Nina思考中...")
                    # 检查 Coze 客户端是否可用
                    if not getattr(self, "coze", None):
                        await self.send_message(group_id, "抱歉，后台未配置API或已达到限额，无法处理你的请求。", user_id)
                        return

                    # ==== 构造并记录要传给 workflow 的参数 ====
                    # 根据工作流的输入定义（开始节点显示为 str.input）
                    parameters_dict = {
                        "input": ask_text
                    }
                    self.logger.debug(f"准备调用 Coze workflow id={COZE_WORKFLOW_ID} parameters={parameters_dict}")

                    try:
                        # 把 dict 传给 parameters
                        resp = await self.coze.workflows.runs.create(
                            workflow_id=COZE_WORKFLOW_ID,
                            parameters=parameters_dict,
                            # 工作流异步执行并立即返回
                            is_async=True
                        )
                        # ===== 记录到 API 日志文件 =====
                        try:
                            debug_url = None
                            if hasattr(resp, "debug_url"):
                                debug_url = resp.debug_url
                            elif isinstance(resp, dict):
                                debug_url = resp.get("debug_url")
                            # 记录：时间会由 handler 自动添加，记录群/用户/输入/返回的 debug_url / resp 简要
                            if getattr(self, "api_logger", None):
                                # 为了不把大量 resp 对象直接 dump（可能含非序列化项），只记录常用摘要字段
                                resp_summary = {}
                                if isinstance(resp, dict):
                                    # 取常见字段
                                    for k in ("status", "id", "data"):
                                        if k in resp:
                                            resp_summary[k] = resp[k]
                                else:
                                    # 如果是 SDK 对象，尽量取 resp.data
                                    try:
                                        resp_summary = {"data": getattr(resp, "data", None)}
                                    except Exception:
                                        resp_summary = {"repr": repr(resp)}
                                self.api_logger.info(
                                    f"group={group_id}, user={user_id}, input={ask_text}, debug_url={debug_url}, resp={json.dumps(resp_summary, ensure_ascii=False, default=str)}")
                            else:
                                # 若 api_logger 未初始化，则将信息写到主 logger
                                self.logger.info(
                                    f"(API_LOG_FILE 未配置) group={group_id}, user={user_id}, input={ask_text}, debug_url={debug_url}")
                        except Exception as e:
                            self.logger.warning(f"写入 API 日志时出错: {e}")
                        # ===== 记录结束 =====

                    except Exception as e:
                        self.logger.error(f"调用 Coze workflow 失败: {e}")
                        await self.send_message(group_id, f"调用 AI 服务出错：{e}", user_id)
                        return

                    # ==== 解析返回，兼容 resp.data 为 dict 或 字符串 JSON 的多种情况 ====
                    raw_data = None
                    if resp is None:
                        raw_data = None
                    elif hasattr(resp, "data"):
                        raw_data = resp.data
                    else:
                        raw_data = resp

                    # 如果 raw_data 是字符串，尝试解析为 JSON（处理嵌套 JSON 字符串）
                    try:
                        if isinstance(raw_data, str):
                            parsed = json.loads(raw_data)
                        else:
                            parsed = raw_data
                    except Exception:
                        parsed = {"output": str(raw_data)}

                    # 从 parsed 中提取最可能的文本字段
                    output_text = None
                    if isinstance(parsed, dict):
                        # 常见字段名优先级
                        for k in ("output", "result", "text", "outputs"):
                            if k in parsed and parsed[k] is not None:
                                output_text = parsed[k]
                                break
                        # 如果 outputs 是 dict/list，序列化为字符串
                        if output_text is None and "outputs" in parsed:
                            try:
                                output_text = json.dumps(parsed["outputs"], ensure_ascii=False)
                            except Exception:
                                output_text = str(parsed["outputs"])
                    else:
                        output_text = str(parsed)

                    # 如果 output_text 本身是 JSON 字符串，则再解析一次以取出内部文本
                    if isinstance(output_text, str):
                        s = output_text.strip()
                        if (s.startswith("{") and s.endswith("}")) or (s.startswith("[") and s.endswith("]")):
                            try:
                                inside = json.loads(output_text)
                                if isinstance(inside, (dict, list)):
                                    output_text = json.dumps(inside, ensure_ascii=False, indent=2)
                                else:
                                    output_text = str(inside)
                            except Exception:
                                pass

                    if not output_text:
                        output_text = "抱歉，未从 AI 返回有效内容或服务暂不可用。"

                    # 若文本过长则分段发送；首条仍 @ 发消息的人
                    MAX_LEN = 1500
                    if len(output_text) <= MAX_LEN:
                        await self.send_message(group_id, output_text, user_id)
                    else:
                        parts = [output_text[i:i + MAX_LEN] for i in range(0, len(output_text), MAX_LEN)]
                        await self.send_message(group_id, parts[0], user_id)
                        for p in parts[1:]:
                            await self.send_message(group_id, p)
                    return

            # 实名检查：@Nina trueName
            if clean_message.lower().strip() == "truename":
                # 依旧使用 cards 的白名单逻辑，避免随便在哪个群都能查实名
                if str(group_id) not in CHECK_GROUPS:
                    await self.send_message(group_id, "⚠️ 当前群不在允许检查实名的白名单中。")
                else:
                    try:
                        # 权限条件：群管理员 / 群主 或 在 CHECK_ADMIN_GROUPS_ID 指定的管理员群内
                        is_admin = await self.is_user_admin(group_id, user_id)
                        allowed_via_admin_group = False

                        if not is_admin:
                            try:
                                admin_group_info = await self.get_group_member_info(
                                    CHECK_ADMIN_GROUPS_ID, user_id
                                )
                                if admin_group_info and isinstance(admin_group_info, dict):
                                    if admin_group_info.get("retcode") == 0:
                                        allowed_via_admin_group = True
                                    else:
                                        if admin_group_info.get("user_id") or admin_group_info.get("userId"):
                                            allowed_via_admin_group = True
                            except Exception as inner_e:
                                self.logger.debug(
                                    f"检查管理员群 ({CHECK_ADMIN_GROUPS_ID}) 成员信息时出错: {inner_e}"
                                )

                        if is_admin or allowed_via_admin_group:
                            await self.check_group_true_name(group_id)
                        else:
                            await self.send_message(group_id, "❌ 权限不足。")
                    except Exception as e:
                        self.logger.error(f"执行实名检查时出错: {e}")
                        await self.send_message(group_id, "执行实名检查时出错，请稍后重试。")

                return

            # 如果用户发送 "@Nina cards" 或包含 "cards" / "检查花名" 等关键词，执行权限检查并触发名片检查
            if any(k in clean_message.lower() for k in ["cards", "检查花名", "检查群名片", "检查班级名片"]):
                # 仅对允许检查的白名单群执行
                if str(group_id) not in CHECK_GROUPS:
                    await self.send_message(group_id,
                                            f"⚠️ 当前群不在允许检查的白名单中。")
                else:
                    try:
                        # 权限判断：群管理员/群主 或 用户在指定的管理员群 CHECK_ADMIN_GROUPS_ID 中
                        is_admin = await self.is_user_admin(group_id, user_id)
                        allowed_via_admin_group = False

                        # 只有在调用者不是当前群管理员/群主时，才去检查其是否属于管理员群
                        if not is_admin:
                            try:
                                # 检查用户是否在 CHECK_ADMIN_GROUPS_ID 指定的群中
                                admin_group_info = await self.get_group_member_info(CHECK_ADMIN_GROUPS_ID, user_id)
                                if admin_group_info and isinstance(admin_group_info, dict):
                                    # 当 API 返回 retcode==0 时，说明该用户在该群内（有权限）
                                    if admin_group_info.get('retcode') == 0:
                                        allowed_via_admin_group = True
                                    else:
                                        # 有些 API 直接返回 member dict（无 retcode），也视为存在
                                        if admin_group_info.get('user_id') or admin_group_info.get('userId'):
                                            allowed_via_admin_group = True
                            except Exception as inner_e:
                                # 检查管理员群成员信息出错，不阻塞主流程，记录日志
                                self.logger.debug(f"检查管理员群 ({CHECK_ADMIN_GROUPS_ID}) 成员信息时出错: {inner_e}")

                        if is_admin or allowed_via_admin_group:
                            await self.check_group_nicknames(group_id)
                        else:
                            await self.send_message(group_id, "❌ 权限不足。")
                    except Exception as e:
                        self.logger.error(f"执行名片检查时出错: {e}")
                        await self.send_message(group_id, "执行名片检查时出错，请稍后重试。")

                # 命令处理完成，返回
                return

            # 晚安功能
            if FEATURES["mute"] and any(keyword in clean_message.lower() for keyword in GOODNIGHT_VARIANTS):
                if str(group_id) not in GREETING_BAN_GROUP_ID:
                    self.logger.info(f"执行禁言功能，用户: {user_id}")
                    mute_result = await self.mute_user(group_id, user_id, duration=1)
                    if mute_result:
                        response = random.choice(self.goodnight_responses)
                        await self.send_message(group_id, response, user_id)
                    return
                else:
                    self.logger.info(f"不执行晚安功能，群{group_id}在黑名单中")

            # 早安功能
            if FEATURES["greeting"] and any(keyword in clean_message.lower() for keyword in GOODMORNING_VARIANTS):
                if str(group_id) not in GREETING_BAN_GROUP_ID:
                    self.logger.info(f"执行早安功能，用户: {user_id}")

                    # 获取用户统计信息，提供个性化早安
                    user_stats = self.user_interaction_stats.get(user_id, {})
                    total_interactions = user_stats.get('total_interactions', 0)

                    if total_interactions > 50:
                        response = f"早安！老朋友~ 今天也要保持好心情哦！ ☀️"
                    elif total_interactions > 10:
                        response = f"早上好呀！熟悉的朋友~ "
                    else:
                        response = random.choice(self.goodmorning_responses)

                    await self.send_message(group_id, response, user_id)
                    return
                else:
                    self.logger.info(f"不执行早安功能，群{group_id}在黑名单中")

            # 普通问候功能
            if FEATURES["greeting"] and any(keyword in clean_message.lower() for keyword in GREETING_VARIANTS):
                if str(group_id) not in GREETING_BAN_GROUP_ID:
                    self.logger.info(f"执行问候功能，用户: {user_id}")

                    # 获取用户统计信息，提供个性化问候
                    user_stats = self.user_interaction_stats.get(user_id, {})
                    total_interactions = user_stats.get('total_interactions', 0)

                    if total_interactions > 50:
                        greeting = f"哇！是老朋友呢~ 我们已经互动了{total_interactions}次了！{MESSAGES['greeting']}"
                    elif total_interactions > 10:
                        greeting = f"熟悉的朋友~ {MESSAGES['greeting']}"
                    else:
                        greeting = MESSAGES["greeting"]

                    await self.send_message(group_id, greeting, user_id)
                    return
                else:
                    self.logger.info(f"不执行问候功能，群{group_id}在黑名单中")

            # 统计功能
            if any(keyword in clean_message.lower() for keyword in ['统计', 'stats', '数据']):
                if str(group_id) not in STATE_BAN_GROUP_ID:
                    user_stats = self.user_interaction_stats.get(user_id, {})
                    stats_msg = f"""📊 您的互动统计：
💬 发送消息: {user_stats.get('messages', 0)}次
👆 戳戳次数: {user_stats.get('pokes', 0)}次  
⚡ 使用命令: {user_stats.get('commands', 0)}次
🎯 总互动: {user_stats.get('total_interactions', 0)}次
⏰ 最后活跃: {user_stats.get('last_interaction', datetime.now()).strftime('%Y-%m-%d %H:%M')}"""
                    await self.send_message(group_id, stats_msg, user_id)
                    return
                else:
                    self.logger.info(f"不执行统计功能，群{group_id}在黑名单中")

            # 缓存状态
            if any(keyword in clean_message.lower() for keyword in ['缓存', 'cache', '状态']):
                if str(group_id) not in CACHE_BAN_GROUP_ID:
                    cache_msg = f"""🗃️ 缓存状态：
💾 消息缓存: {len(self.message_cache)}条
🎵 语音缓存: {len(self.voice_cache)}条
🖼️ 图片缓存: {len(self.image_cache)}条
👥 用户数据: {len(self.user_interaction_stats)}个
🧹 上次清理: {self.last_cache_cleanup.strftime('%H:%M:%S')}"""
                    await self.send_message(group_id, cache_msg, user_id)
                    return
                else:
                    self.logger.info(f"不执行缓存功能，群{group_id}在黑名单中")

            # 清理缓存
            if any(keyword in clean_message.lower() for keyword in ['clean', 'clear', '清空', '清理']):
                if str(group_id) not in CACHE_BAN_GROUP_ID:
                    before_msg = len(self.message_cache)
                    before_voice = len(self.voice_cache)
                    before_image = len(self.image_cache)
                    before_user = len(self.user_interaction_stats)

                    # 强制清理所有缓存
                    self.message_cache.clear()
                    self.voice_cache.clear()
                    self.image_cache.clear()
                    # 保留最近24小时的用户数据
                    current_time = datetime.now()
                    expired_users = []
                    for user_id_key, stats in self.user_interaction_stats.items():
                        if (current_time - stats["last_interaction"]).total_seconds() > 86400:  # 24小时
                            expired_users.append(user_id_key)
                    for user_id_key in expired_users:
                        del self.user_interaction_stats[user_id_key]

                    self.last_cache_cleanup = current_time

                    cleaned_msg = f"""🧹 缓存清理完成！
📊 清理统计:
💾 消息: {before_msg} → {len(self.message_cache)}
🎵 语音: {before_voice} → {len(self.voice_cache)}
🖼️ 图片: {before_image} → {len(self.image_cache)}
👥 用户: {before_user} → {len(self.user_interaction_stats)}"""
                    await self.send_message(group_id, cleaned_msg, user_id)
                    return
                else:
                    self.logger.info(f"不执行清理缓存功能，群{group_id}在黑名单中")

            # 帮助功能
            if any(keyword in clean_message.lower() for keyword in HELP_VARIANTS):
                if str(group_id) not in HELP_BAN_GROUP_ID:
                    self.logger.info(f"执行帮助功能，用户: {user_id}")
                    enhanced_help = """🤖 Nina的功能菜单！
 @我 + \"晚安\" - 开启睡眠模式
 @我 + \"早安\" - 早安问候
 @我 + \"你好\" - 问候回复  
 @我 + \"统计\" - 查看互动数据
️ @我 + \"缓存\" - 查看缓存状态
 @我 + \"清理缓存\" - 手动清理缓存
 @我 + \"帮助\" - 显示此菜单

 特殊功能：
 戳一戳我 - 我会戳回去哦~
 撤回消息 - 我会帮你复读(支持文字/语音/图片)
 自动统计 - 记录大家的互动数据
 私聊我 - 我会提醒你去群里找我~

 更多功能开发中..."""
                    await self.send_message(group_id, enhanced_help, user_id)
                    return
                # 未命中任何命令
                self.logger.debug(f"消息 '{clean_message}' 未匹配任何功能关键词")

    async def handle_notice(self, data):
        """处理通知消息"""
        notice_type = data.get("notice_type")

        # 处理戳一戳
        if notice_type == "notify" and data.get("sub_type") == "poke" and FEATURES["wink"]:
            group_id = data.get("group_id")
            user_id = data.get("user_id")  # 戳人的用户
            target_id = data.get("target_id")  # 被戳的用户

            # 检查是否戳的是机器人
            if str(target_id) == str(BOT_QQ) and self.is_group_allowed(group_id):
                self.logger.info(f"收到戳一戳: 群{group_id} 用户{user_id}戳了机器人")

                # 更新统计
                self.update_user_stats(user_id, 'pokes')

                if str(group_id) not in WINK_BAN_GROUP_ID:
                    # 随机选择回应
                    response = random.choice(self.poke_responses)

                    # 50% 概率戳回去，50% 概率发消息回应
                    if random.random() < 0.5:
                        await self.send_poke(group_id, user_id)
                        await self.send_message(group_id, response, user_id)
                    else:
                        await self.send_message(group_id, response, user_id)

        # 处理撤回消息
        elif FEATURES.get("repeat") and notice_type == "group_recall":
            group_id = data.get("group_id")
            user_id = data.get("user_id")
            message_id = data.get("message_id")
            operator_id = data.get("operator_id")
            if not self.is_group_allowed(group_id) or str(group_id) in REPEAT_BAN_GROUP_ID or str(
                    user_id) in ALLOW_REPEAT_USER_ID:
                return

            actual_operator = operator_id if operator_id else user_id
            self.logger.info(
                f"检测到撤回消息，群: {group_id}, 消息ID: {message_id}, 触发人: {user_id}, 操作人: {operator_id}")

            if message_id not in self.message_cache:
                self.logger.info(f"撤回消息 {message_id} 无缓存，不复读")
                return

            cached_msg = self.message_cache.get(message_id, {})
            original_user_id = cached_msg.get("user_id")
            original_message = cached_msg.get("message", "")

            # 如果撤回的是机器人自己的消息 -> 不复读
            if str(original_user_id) == str(BOT_QQ):
                self.logger.info(f"被撤回的消息由机器人发送（{original_user_id}），不复读")
                del self.message_cache[message_id]
                return

            # 只有管理员撤回自己发的消息或 普通成员撤回自己的消息才复读
            is_admin = await self.is_user_admin(group_id, actual_operator)
            if is_admin:
                self.logger.info(f"管理员撤回了消息，不复读")
                return

            # 只有当操作者撤回自己的消息时才复读
            if str(actual_operator) != str(original_user_id):
                self.logger.info(f"操作者({actual_operator})不是消息发送者({original_user_id})，不复读")
                del self.message_cache[message_id]
                return

            # 如果走到这里，说明操作者撤回的是自己的消息，可以复读
            self.logger.info(f"{'管理员' if is_admin else '普通成员'}撤回了自己的消息，准备复读")

            # 检查是否是语音/视频/图片
            is_media = any(tag in original_message for tag in ["[CQ:record", "[CQ:video", "[CQ:image", "[CQ:file"])
            if is_media:
                # 第一条：提示 + @ 发送者
                await self.send_message(group_id, MESSAGES["recall_detected"], user_id=original_user_id)

                # 尝试从 attachments 中获取真实媒体资源（优先使用 image -> voice）
                attachments = cached_msg.get("attachments", {}) or {}
                sent = False

                # --- 尝试图片 ---
                if not sent and attachments.get("image"):
                    meta = attachments["image"].get("file_meta") or attachments["image"].get("image_info") or {}
                    # 先尝试从标准化 meta 中找到合适的引用
                    file_ref = None
                    if isinstance(meta, dict):
                        # 优先 url，其次 file 本地路径，其次 base64
                        file_ref = meta.get("url") or meta.get("file")
                        base64_data = meta.get("base64")
                    else:
                        file_ref = str(meta)
                        base64_data = None

                    # 如果有 url/file，优先直接发送（send_group_msg 支持 http/url 或 file:// 或 base64://）
                    if file_ref:
                        try:
                            result = await self.send_message(group_id, [{"type": "image", "data": {"file": file_ref}}])
                            # send_message 返回 NapCat 的响应 dict，优先判断 retcode==0
                            if result and isinstance(result, dict) and result.get("retcode") == 0:
                                sent = True
                                self.logger.info(f"复读撤回图片（使用附件引用）: {file_ref}")
                            else:
                                self.logger.debug(f"用引用发送图片未成功，尝试降级。引用={file_ref}，resp={result}")
                        except Exception as e:
                            self.logger.debug(f"用引用发送图片异常，尝试降级: {e}")

                    # 若未发送成功且有 base64，则尝试 base64 方式发送（加前缀 base64://）
                    if not sent:
                        # 尝试从 meta 或 raw 中取 base64
                        base64_data = (meta.get("base64") if isinstance(meta, dict) else None) or None
                        if base64_data:
                            try:
                                base64_ref = f"base64://{base64_data}"
                                result = await self.send_message(group_id,
                                                                 [{"type": "image", "data": {"file": base64_ref}}])
                                if result and isinstance(result, dict) and result.get("retcode") == 0:
                                    sent = True
                                    self.logger.info("复读撤回图片（使用 base64）")
                                else:
                                    self.logger.debug(f"base64 发送也失败: resp={result}")
                            except Exception as e:
                                self.logger.debug(f"base64 发送失败: {e}")

                    # 最后：如果还是没发成功，尝试回退到原始 CQ 文本发送
                    if not sent:
                        try:
                            await self.send_message(group_id, original_message)
                            self.logger.info("复读撤回图片（回退到原始CQ文本）")
                            sent = True
                        except Exception as e:
                            self.logger.error(f"回退发送原始CQ失败: {e}")

                # --- 尝试语音 ---
                if not sent and attachments.get("voice"):
                    meta = attachments["voice"].get("file_meta") or attachments["voice"].get("voice_info") or {}
                    url = None
                    if isinstance(meta, dict):
                        url = meta.get("url") or meta.get("file") or meta.get("file_url") or meta.get("path")
                        data_field = meta.get("data")
                        if not url and isinstance(data_field, dict):
                            url = data_field.get("url") or data_field.get("file") or data_field.get("file_url")
                        if not url and isinstance(data_field, str):
                            url = data_field
                    elif isinstance(meta, str):
                        url = meta

                    if url:
                        try:
                            # 发送语音：以消息段数组发送
                            await self.send_message(group_id, [{"type": "record", "data": {"file": url}}])

                            sent = True
                            self.logger.info(f"复读撤回语音（使用附件 url）: {url}")
                        except Exception as e:
                            self.logger.debug(f"发送语音复读失败，回退到原始CQ: {e}")

                # --- 尝试视频 ---
                if not sent and attachments.get("video"):
                    meta = attachments["video"].get("file_meta") or attachments["video"].get("video_info") or {}
                    if isinstance(meta, dict):
                        video_ref = meta.get("url") or meta.get("file")
                    else:
                        video_ref = str(meta)

                    if video_ref:
                        try:
                            await self.send_message(group_id, [{"type": "video", "data": {"file": video_ref}}])
                            sent = True
                            self.logger.info(f"复读撤回视频: {video_ref}")
                        except Exception as e:
                            self.logger.debug(f"发送视频复读失败: {e}")

                # --- 尝试文件 ---
                if not sent and attachments.get("file"):
                    meta = attachments["file"].get("file_meta") or attachments["file"].get("file_info") or {}
                    if isinstance(meta, dict):
                        file_ref = meta.get("url") or meta.get("file")
                    else:
                        file_ref = str(meta)

                    if file_ref:
                        try:
                            await self.send_message(group_id, [{"type": "file", "data": {"file": file_ref}}])
                            sent = True
                            self.logger.info(f"复读撤回文件: {file_ref}")
                        except Exception as e:
                            self.logger.debug(f"发送文件复读失败: {e}")

                # 如果以上策略都没发送成功，退回到原始 CQ 文本（保证兼容性）
                if not sent:
                    await self.send_message(group_id, original_message)

            else:
                # 非媒体类撤回：提示 + 内容一起发
                # clean_text = re.sub(r'\[CQ:(?!face)[^\]]+\]', '', original_message).strip()
                # msg_text = f"{MESSAGES['recall_detected']}\n原消息：{clean_text}"
                msg_text = f"{MESSAGES['recall_detected']}\n原消息：{original_message}"
                await self.send_message(group_id, msg_text, user_id=original_user_id)

            # 清理缓存
            del self.message_cache[message_id]

    async def handle_request(self, data):
        """处理请求消息 (好友申请等)"""
        request_type = data.get("request_type")
        if request_type == "friend":
            # 可以在这里添加自动处理好友申请的逻辑
            self.logger.info(f"收到好友申请: {data}")
        elif request_type == "group":
            # 群邀请处理
            self.logger.info(f"收到群邀请: {data}")

    async def send_startup_notification(self):
        """发送启动通知"""
        if FEATURES["notification"] and ADMIN_QQ:
            try:
                startup_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                # 读取上次异常退出原因
                last_exit_info = ""
                last_exit_reason = None
                try:
                    if os.path.exists(EXIT_LOG_FILE):
                        with open(EXIT_LOG_FILE, 'r', encoding='utf-8') as f:
                            last_exit_reason = f.read().strip()
                            if last_exit_reason:
                                last_exit_info = f"\n⚠️ 上次异常退出: {last_exit_reason}"
                except Exception as e:
                    self.logger.warning(f"读取上次异常日志失败: {e}")

                enhanced_startup_msg = f"""🚀 Nina机器人已启动！
⏰ 启动时间: {startup_time}
{last_exit_info}
🤖 机器人QQ: {BOT_QQ}
🆕 新功能: 
  • 戳一戳回应
  • 语音/图片撤回检测
  • 智能缓存管理
  • 私聊友好回复
  • 管理员撤回过滤
  • 早安问候功能
  • 优化禁言逻辑
  • 群名片检查命令（@Nina cards）
💡 输入\"@机器人 帮助\"查看完整功能"""

                result = await self.send_private_message(ADMIN_QQ, enhanced_startup_msg)
                if result and result.get('retcode') == 0:
                    self.logger.info("启动通知发送成功")
                    # 只有发送成功时才删除退出日志文件，避免丢失
                    try:
                        if last_exit_reason and os.path.exists(EXIT_LOG_FILE):
                            os.remove(EXIT_LOG_FILE)
                    except Exception as e:
                        self.logger.warning(f"删除 EXIT_LOG_FILE 失败: {e}")
                else:
                    self.logger.warning("启动通知发送失败（保留退出日志以便下次重试）")
            except Exception as e:
                self.logger.warning(f"发送启动通知时出错: {e}")
                # 发送启动通知

    async def periodic_cache_cleanup(self):
        """定期缓存清理任务"""
        while self.running:
            try:
                await asyncio.sleep(3600)  # 每60分钟执行一次
                await self.smart_cache_cleanup()
            except Exception as e:
                self.logger.error(f"定期缓存清理出错: {e}")
                await asyncio.sleep(3600)

    # 获取并缓存管理员群成员集合
    async def get_admin_group_members_set(self):
        now = datetime.now()
        if (now - self._admin_group_cache["time"]).total_seconds() < self._admin_group_cache_ttl:
            return self._admin_group_cache["members"]

        members = await self.get_group_members(CHECK_ADMIN_GROUPS_ID, no_cache=True)
        member_set = set()
        if members:
            for m in members:
                uid = m.get('user_id') or m.get('userId') or m.get('qq')
                if uid:
                    member_set.add(str(uid))
        self._admin_group_cache = {"members": member_set, "time": now}
        return member_set

    # ---------------- pending-kick helpers ----------------
    def _new_token(self):
        """生成短 token（8 字符）"""
        return uuid.uuid4().hex[:8]

    def _add_pending_kick(self, group_id, requester_id, violators):
        """
        创建一个 pending kick 条目并返回 token。
        violators: dict(uid_str -> reason_str)
        """
        token = self._new_token()
        # 确保使用字符串键
        self._pending_kicks[token] = {
            "group_id": str(group_id),
            "requester": str(requester_id),
            "violators": dict(violators),
            "created": time.time()
        }
        return token

    def _get_pending_kick(self, token):
        """不删除，返回 pending 条目信息或 None"""
        return self._pending_kicks.get(token)

    def _pop_pending_kick(self, token):
        """取出并删除 pending（若不存在返回 None）"""
        return self._pending_kicks.pop(token, None)

    def _cleanup_expired_pending_kicks(self, expire_seconds=300):
        """
        清理过期的 pending（默认 300 秒 / 5 分钟）。
        建议在 handle_chat_message 的开头周期性调用一次。
        """
        now = time.time()
        to_del = [t for t, info in self._pending_kicks.items() if now - info.get("created", 0) > expire_seconds]
        for t in to_del:
            self._pending_kicks.pop(t, None)

    async def _normalize_check_result_to_dict(self, raw):
        """
        把已有的 check 函数的各种可能返回格式规范成 {uid_str: reason_str}。
        支持：
          - dict(uid->reason)
          - list([uid,...]) -> 给出通用 reason
          - tuple/二元组，如 (list_of_uids, extra_info) -> 用第一个元素
          - None -> {}
        """
        if not raw:
            return {}

        # already a dict: assume uid->reason or uid->(some info)
        if isinstance(raw, dict):
            out = {}
            for k, v in raw.items():
                out[str(k)] = str(v) if v is not None else "不合规（未提供原因）"
            return out

        # list of uids
        if isinstance(raw, (list, tuple, set)):
            # try to detect if element is tuple/dict describing reason
            out = {}
            for item in raw:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    uid = str(item[0])
                    reason = str(item[1])
                    out[uid] = reason
                elif isinstance(item, dict):
                    # dict with single mapping maybe {'user_id':..., 'reason':...}
                    uid = item.get('user_id') or item.get('qq') or item.get('uid')
                    if uid:
                        reason = item.get('reason') or item.get('why') or "不合规（规则触发）"
                        out[str(uid)] = reason
                else:
                    # bare uid
                    out[str(item)] = "不合规（由 detail/cards 检测）"
            return out

        # fallback: single scalar -> treat as no data
        return {}

    async def collect_detail_violators(self, group_id):
        """
        复用现有的 detail 检查，将结果标准化为 {uid: reason}。
        不更改 detail 的实现，只调用并解析其返回。
        """
        try:
            raw = await self.check_group_detail(group_id) if hasattr(self, "check_group_detail") else None
        except TypeError:
            # maybe sync function
            try:
                raw = self.check_group_detail(group_id)
            except Exception:
                raw = None
        except Exception as e:
            self.logger.debug(f"collect_detail_violators: 调用 check_group_detail 出错: {e}")
            raw = None

        return await self._normalize_check_result_to_dict(raw)

    async def collect_nickname_violators(self, group_id):
        """
        复用现有的 cards/nickname 检查函数，将结果标准化为 {uid: reason}。
        """
        raw = None
        # 优先使用批量检查函数名
        if hasattr(self, "check_group_nicknames"):
            try:
                raw = await self.check_group_nicknames(group_id)
            except TypeError:
                try:
                    raw = self.check_group_nicknames(group_id)
                except Exception:
                    raw = None
            except Exception as e:
                self.logger.debug(f"collect_nickname_violators: bulk check 出错: {e}")
                raw = None

        # 如果没有批量函数，尝试遍历群成员并调用 validate_group_card
        if not raw and hasattr(self, "validate_group_card"):
            try:
                members = await self.get_group_members(group_id, no_cache=True)
            except Exception:
                members = await self.get_group_members(group_id) if hasattr(self, "get_group_members") else []

            viols = []
            for m in members or []:
                uid = str(m.get('user_id') or m.get('qq') or m.get('userId') or "")
                if not uid:
                    continue
                # skip owner/admin/bot
                role = (m.get('role') or "").lower()
                if role in ('owner', 'admin') or uid == str(BOT_QQ):
                    continue
                display = (m.get('card') or m.get('nickname') or "").strip()
                try:
                    ok_reason = await self.validate_group_card(display, user_id=uid, group_id=group_id)
                except TypeError:
                    ok_reason = self.validate_group_card(display, user_id=uid, group_id=group_id)
                except Exception as e:
                    ok_reason = (False, f"校验异常: {e}")

                # accept either (ok, reason) or boolean
                if isinstance(ok_reason, tuple) and len(ok_reason) >= 2:
                    ok, reason = ok_reason[0], ok_reason[1]
                elif isinstance(ok_reason, bool):
                    ok, reason = ok_reason, None
                else:
                    # if validate returns something else, treat falsy as violation
                    ok = bool(ok_reason)
                    reason = None

                if not ok:
                    viols.append((uid, reason or "名片校验不通过"))

            raw = viols

        return await self._normalize_check_result_to_dict(raw)

    # -------- 名片校验与批量检查函数 --------
    async def validate_group_card(self, card, user_id=None, group_id=None):
        """
        异步校验规则（允许 助教 / 围观，但需验证是否在管理员群 CHECK_ADMIN_GROUPS_ID 中）:
        - 格式：学号-班级-姓名（三段，用中划线 '-' 分隔）
        - 学号：7 位数字
        - 班级：卓XX（XX 为两位数字）或 助教 或 围观
        - 若班级为 助教 或 围观，则该用户 QQ 必须存在于管理员群 CHECK_ADMIN_GROUPS_ID 中
          • 助教：学号须以 '24' 开头
          • 围观：学号整数值须小于 2400000
        - 姓名：非空
        返回 (ok: bool, reason: str)
        """
        if not card or not isinstance(card, str):
            return False, "名片为空或非字符串"

        # 检查连接符 '-' 前后是否有非法空格（只要有空格紧邻 '-' 即视为非法）
        # 使用前后向断言检测 '- ' 或 ' -' 的任意情况
        if re.search(r'(?<=\s)-|-(?=\s)', card):
            return False, "非法空格"

        parts = card.strip().split('-')
        # 允许 bot 特殊通过
        if parts and parts[0] in ['bot']:
            return True, ""

        if len(parts) != 3:
            return False, "格式错误：请使用 3 段并用 '-' 分隔"

        student_id = parts[0].strip()
        class_part = parts[1].strip()
        name = parts[2].strip()

        # 学号基础校验：7 位数字
        if not re.fullmatch(r'\d{7}', student_id):
            return False, "学号必须为 7 位数字"

        # 快乐群特殊校验
        if str(group_id) == GROUP_HAPPY:
            if not class_part.startswith('卓'):
                if class_part not in major:
                    return False, "班级需以“卓”开头或为专业或为“领军”"
            else:
                tail = class_part[1:]
                if not re.fullmatch(r'\d{2}', tail):
                    return False, "班级中‘卓’后需紧跟两位数字"

        # 嘉定高程/oop
        if str(group_id) == GROUP_GAOCHENG or str(group_id) == GROUP_OOP:
            if class_part not in major:
                return False, "班级需为对应专业"

        if class_part in ['助教', '围观'] and str(group_id) in DETAIL_WHITELIST_FILES:
            # ========== 加载白名单 ==========
            whitelist_qq = set()
            whitelist_info = {}
            if hasattr(self, 'DETAIL_WHITELIST_FILES') or 'DETAIL_WHITELIST_FILES' in globals():
                whitelist_config = getattr(self, 'DETAIL_WHITELIST_FILES', None) or globals().get(
                    'DETAIL_WHITELIST_FILES',
                    {})
            if str(group_id) in whitelist_config:
                whitelist_file = whitelist_config[str(group_id)]
                whitelist_qq, whitelist_info = self.load_whitelist_from_csv(whitelist_file)
                self.logger.info(f"群 {group_id} 加载白名单: {len(whitelist_qq)} 人")
            # ====================================
            self.logger.debug(f"跳过白名单用户: {user_id} ({whitelist_info.get(str(user_id), '未知')})")
            pass

        # 当班级为 助教 或 围观 时，需要验证用户是否在管理员群中
        if class_part in ['助教', '围观'] and str(group_id) not in DETAIL_WHITELIST_FILES:
            if not user_id:
                return False, "需要提供用户 QQ 以验证管理员群成员资格"

            if str(group_id) != GROUP_OOP:
                # 检查用户是否在管理员群 CHECK_ADMIN_GROUPS_ID 中
                admin_members = await self.get_admin_group_members_set()
                if str(user_id) not in admin_members:
                    return False, f"班级为“{class_part}”的用户必须在管理员群中"

            # 进一步的学号规则
            if class_part == '助教':
                if not student_id.startswith('24') and str(group_id) != GROUP_OOP:
                    return False, "助教的学号必须以 '24' 开头"
                if str(group_id) == GROUP_OOP:
                    if int(student_id) >= 2400000:
                        return False, "助教的学号须小于 2400000"
            else:  # 围观
                try:
                    if int(student_id) >= 2400000:
                        return False, "围观的学号须小于 2400000"
                except ValueError:
                    return False, "学号非数字，无法判定是否为合法围观学号"
        elif class_part == '领军' and str(group_id) == GROUP_ZHUO:
            pass
        else:
            if str(group_id) == GROUP_ZHUO:
                #  卓XX 校验逻辑
                if not class_part.startswith('卓'):
                    return False, "班级需以“卓”开头或为“助教/围观”或为“领军”"
                tail = class_part[1:]
                if not re.fullmatch(r'\d{2}', tail):
                    return False, "班级中‘卓’后需紧跟两位数字"
            elif str(group_id) == GROUP_AIB:
                if class_part != "AI拔":
                    return False, "班级需为“AI拔”"

        if not name:
            return False, "姓名不能为空"

        return True, ""

    async def check_group_true_name(self, group_id):
        """
        实名检查：
        - 实名单 CSV：qq, 学号, 姓名
        - 群名片格式：学号-专业-姓名
        - 只检查实名单中出现的 QQ，不在实名单里的成员一律跳过
        - 比对内容：学号 + 姓名
        """
        try:
            realname_map = self.load_realname_from_csv(REALNAME_CSV_FILE)
        except NameError:
            self.logger.error("REALNAME_CSV_FILE 未在配置中定义")
            await self.send_message(group_id, "未配置实名单文件路径，无法进行实名检查。")
            return

        if not realname_map:
            await self.send_message(group_id, "实名单为空或读取失败，无法进行实名检查。")
            return

        members = await self.get_group_members(group_id, no_cache=True)
        if not members:
            await self.send_message(group_id, "无法获取群成员列表，实名检查失败。")
            return

        total_checked = 0  # 在实名单内、且身在本群的成员数量
        ok_count = 0  # 学号 + 姓名 完全匹配的
        mismatches = []  # 保存不一致的成员信息

        for m in members:
            user_id = m.get("user_id") or m.get("userId") or m.get("qq")
            if not user_id:
                continue
            qq_str = str(user_id)

            role = (m.get('role') or m.get('last_role') or "").lower()
            if role in ['owner', 'admin']:
                continue

            # 只检查实名单中存在的 QQ
            if qq_str not in realname_map:
                continue

            total_checked += 1
            expected_sid, expected_name = realname_map[qq_str]

            card = (m.get("card") or m.get("card_name") or m.get("group_card") or "").strip()
            nickname = (m.get("nickname") or m.get("nick") or "").strip()

            # 使用现有的解析函数：默认解析学号-专业-姓名
            student_id, major, name = self.parse_member_info(card, nickname)

            display_name = card or nickname or f"QQ:{qq_str}"

            # 实名检查只关注学号 + 姓名
            if student_id == expected_sid and name == expected_name:
                ok_count += 1
            else:
                mismatches.append(
                    (qq_str, display_name, expected_sid, expected_name, student_id, name)
                )

        # 汇总输出（只发一条消息）
        if total_checked == 0:
            await self.send_message(
                group_id,
                "实名检查结果：当前群内没有出现在实名单中的成员，无需检查。"
            )
            return

        if not mismatches:
            await self.send_message(
                group_id,
                f"实名检查完成：实名单中共有 {total_checked} 位成员在本群，"
                f"所有成员的学号及姓名均与实名记录一致"
            )
            return

        # 有不一致，整理到一条消息里
        lines = []
        for qq_str, display_name, exp_sid, exp_name, got_sid, got_name in mismatches:
            lines.append(
                f"[CQ:at,qq={qq_str}] "
                f"名片：\"{display_name}\"；"
                f"实名记录：{exp_sid}-{exp_name}；"
                f"解析结果：{(got_sid or '无学号')}-{(got_name or '无姓名')}"
            )

        msg = (
                f"实名检查完成：实名单中共有 {total_checked} 位成员在本群，"
                f"其中 {len(mismatches)} 位成员的学号/姓名与实名记录不一致：\n"
                + "\n".join(lines)
        )
        await self.send_message(group_id, msg)

    async def check_group_nicknames(self, group_id):
        """
        批量检查群成员名片（忽略 owner/admin 和机器人自身）。
        对每个不合规成员统一 @ 提醒并给出改进语句（使用 NAME_CHECK_EXAMPLES）。
        """
        # 强制刷新一次，确保信息最新
        members = await self.get_group_members(group_id)
        if not members:
            await self.send_message(group_id, "无法获取群成员列表或群成员为空。")
            return

        failures = []
        for m in members:
            user_id = m.get('user_id') or m.get('userId') or m.get('qq') or m.get('user_id')
            if not user_id:
                continue
            if str(user_id) == str(BOT_QQ) or str(user_id) in TEACHER_ID:
                continue
            role = (m.get('role') or m.get('last_role') or "").lower()
            if role in ['owner', 'admin']:
                continue
            card = m.get('card') or m.get('card_name') or m.get('group_card') or m.get('nickname') or m.get(
                'nick') or ""
            display_name = (card or "").strip()
            ok, reason = await self.validate_group_card(display_name, user_id=user_id, group_id=group_id)
            if not ok:
                failures.append((user_id, display_name, reason))

        if not failures:
            await self.send_message(group_id, "所有非管理员成员的群名片均符合规定。")
            return {}

        # 拼接所有不合规成员的 @ 和原因
        at_list = []
        for user_id, display_name, reason in failures:
            at_list.append(f"[CQ:at,qq={user_id}] “{display_name}” {reason}")

        # 合并为一条消息
        if str(group_id) == GROUP_ZHUO:
            all_msg = (
                    f"检查完成：共发现 {len(failures)} 个不符合规定的名片，请尽快修改：\n" +
                    "\n".join(at_list) +
                    f"\n\n正确示例：{NAME_CHECK_EXAMPLES['ZHUO_example']}\n{NAME_CHECK_EXAMPLES['LINGJUN_example']}\n请关注群公告。"
            )
        elif str(group_id) == GROUP_AIB:
            all_msg = (
                    f"检查完成：共发现 {len(failures)} 个不符合规定的名片，请尽快修改：\n" +
                    "\n".join(at_list) +
                    f"\n\n正确示例：{NAME_CHECK_EXAMPLES['AI_example']}\n 请关注群公告。"
            )
        else:
            all_msg = (
                    f"检查完成：共发现 {len(failures)} 个不符合规定的名片，请尽快修改：\n" +
                    "\n".join(at_list) +
                    f"\n\n请关注群公告。"
            )

        await self.send_message(group_id, all_msg)
        return {str(user_id): reason for user_id, display_name, reason in failures}

    def load_namelist_from_file(self, file_path):
        """
        从txt文件加载选课名单（学号-专业-姓名格式），自动检测编码
        :param file_path: 文件路径
        :return: (学号集合, 姓名集合, 完整信息字典)
        """
        try:
            if not os.path.exists(file_path):
                self.logger.warning(f"选课名单文件不存在: {file_path}")
                return set(), set(), {}

            # 尝试多种编码格式
            encodings = ['utf-8', 'gbk', 'gb2312', 'utf-8-sig']
            file_content = None
            used_encoding = None

            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        file_content = f.read()
                        used_encoding = encoding
                        break
                except UnicodeDecodeError:
                    continue

            if file_content is None:
                self.logger.error(f"无法用常见编码读取文件: {file_path}")
                return set(), set(), {}

            self.logger.info(f"使用 {used_encoding} 编码读取文件: {file_path}")

            student_ids = set()
            names = set()
            full_info = {}  # {学号: (专业, 姓名)}

            for line_num, line in enumerate(file_content.strip().split('\n'), 1):
                line = line.strip()
                if not line:  # 忽略空行
                    continue

                # 解析 学号-专业-姓名 格式
                parts = line.split('-')
                if len(parts) != 3:
                    self.logger.warning(f"选课名单第{line_num}行格式错误: {line}")
                    continue

                student_id = parts[0].strip()
                major = parts[1].strip()
                name = parts[2].strip()

                if student_id and major and name:
                    student_ids.add(student_id)
                    names.add(name)
                    full_info[student_id] = (major, name)
                else:
                    self.logger.warning(f"选课名单第{line_num}行数据不完整: {line}")

            self.logger.info(f"从 {file_path} 加载了 {len(student_ids)} 条选课记录")
            return student_ids, names, full_info

        except Exception as e:
            self.logger.error(f"加载选课名单文件失败 {file_path}: {e}")
            return set(), set(), {}

    def load_whitelist_from_csv(self, file_path):
        """
        从CSV文件加载白名单（每行格式：QQ号,群昵称）
        :param file_path: CSV文件路径
        :return: (QQ号集合, QQ号->昵称字典)
        """
        try:
            if not os.path.exists(file_path):
                self.logger.warning(f"白名单文件不存在: {file_path}")
                return set(), {}

            encodings = ['utf-8', 'gbk', 'gb2312', 'utf-8-sig']
            whitelist_qq = set()
            whitelist_info = {}  # {qq: nickname}

            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        for line_num, line in enumerate(f, 1):
                            line = line.strip()
                            if not line:  # 跳过空行
                                continue

                            parts = line.split(',')
                            if len(parts) >= 2:
                                qq = parts[0].strip()
                                nickname = parts[1].strip()
                                if qq:
                                    whitelist_qq.add(qq)
                                    whitelist_info[qq] = nickname
                            else:
                                self.logger.warning(f"白名单第{line_num}行格式错误: {line}")

                        self.logger.info(f"从 {file_path} 加载了 {len(whitelist_qq)} 个白名单QQ号")
                        return whitelist_qq, whitelist_info

                except UnicodeDecodeError:
                    continue

            self.logger.error(f"无法读取白名单文件: {file_path}")
            return set(), {}

        except Exception as e:
            self.logger.error(f"加载白名单文件失败 {file_path}: {e}")
            return set(), {}

    def load_realname_from_csv(self, file_path):
        """
        从 CSV 实名单读取 qq, 学号, 姓名
        自动检测编码；返回 {qq_str: (student_id, name)}
        """
        # 文件不存在直接返回空
        if not file_path or not os.path.exists(file_path):
            self.logger.warning(f"实名单文件不存在: {file_path}")
            return {}

        encodings = ['utf-8', 'gbk', 'gb2312', 'utf-8-sig']
        realname_map = {}

        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    for line_num, line in enumerate(f, 1):
                        line = line.strip()
                        if not line:
                            continue
                        parts = line.split(',')
                        # 要求：qq, 学号, 姓名
                        if len(parts) < 3:
                            self.logger.warning(f"实名单第 {line_num} 行格式错误: {line}")
                            continue
                        qq = parts[0].strip()
                        student_id = parts[1].strip()
                        name = parts[2].strip()
                        if not (qq and student_id and name):
                            self.logger.warning(f"实名单第 {line_num} 行数据不完整: {line}")
                            continue
                        realname_map[str(qq)] = (student_id, name)

                self.logger.info(
                    f"从 {file_path} 加载实名信息 {len(realname_map)} 条（编码 {encoding}）"
                )
                return realname_map

            except UnicodeDecodeError:
                # 当前编码不行，换下一个
                continue
            except Exception as e:
                self.logger.error(f"读取实名单失败（编码 {encoding}）: {e}")
                return {}

        # 所有编码都失败
        self.logger.error(f"无法读取实名单文件: {file_path}")
        return {}

    def parse_member_info(self, card, nickname=""):
        """
        解析成员信息（学号-专业-姓名格式）
        :param card: 群名片
        :param nickname: 昵称（备用）
        :return: (学号, 专业, 姓名)
        """
        display_name = card.strip() if card else nickname.strip()

        if not display_name or '-' not in display_name:
            return None, None, display_name  # 无法解析，返回原始显示名

        parts = display_name.split('-')
        if len(parts) != 3:
            return None, None, display_name  # 格式不正确

        student_id = parts[0].strip()
        major = parts[1].strip()
        name = parts[2].strip()

        return student_id, major, name

    async def check_group_detail(self, group_id):
        """
        检查群成员是否在对应的选课名单中，要求学号、姓名、专业完全匹配
        """
        # 检查是否是支持的群
        if str(group_id) not in DETAIL_GROUP_MAPPING:
            await self.send_message(group_id, "当前群不支持detail功能")
            return {}

        # 获取对应的名单文件路径
        namelist_file = DETAIL_GROUP_MAPPING[str(group_id)]

        # 加载选课名单
        valid_student_ids, valid_names, full_info = self.load_namelist_from_file(namelist_file)
        if not valid_student_ids and not valid_names:
            await self.send_message(group_id, "无法加载选课名单，请检查文件是否存在或格式是否正确")
            return

        # 加载白名单
        whitelist_qq = set()
        whitelist_info = {}
        if hasattr(self, 'DETAIL_WHITELIST_FILES') or 'DETAIL_WHITELIST_FILES' in globals():
            whitelist_config = getattr(self, 'DETAIL_WHITELIST_FILES', None) or globals().get('DETAIL_WHITELIST_FILES',
                                                                                              {})
            if str(group_id) in whitelist_config:
                whitelist_file = whitelist_config[str(group_id)]
                whitelist_qq, whitelist_info = self.load_whitelist_from_csv(whitelist_file)
                self.logger.info(f"群 {group_id} 加载白名单: {len(whitelist_qq)} 人")


        # 获取群成员
        members = await self.get_group_members(group_id, no_cache=True)
        if not members:
            await self.send_message(group_id, "无法获取群成员列表")
            return

        # 检查非管理员成员
        not_in_list = []  # 完全不在名单中
        student_id_mismatch = []  # 学号不匹配
        major_mismatch = []  # 专业不匹配
        name_mismatch = []  # 姓名不匹配
        parse_failed = []  # 无法解析群名片格式

        for member in members:
            user_id = member.get('user_id')
            role = member.get('role', '').lower()

            # 跳过机器人自己、管理员和群主
            if (str(user_id) == str(BOT_QQ) or
                    role in ['owner', 'admin'] or
                    str(user_id) in TEACHER_ID):
                continue

            if str(user_id) in DETAIL_ALLOWED_USER:
                continue

            # 跳过白名单用户
            if str(user_id) in whitelist_qq and str(group_id) in DETAIL_WHITELIST_FILES:
                self.logger.debug(f"跳过白名单用户: {user_id} ({whitelist_info.get(str(user_id), '未知')})")
                continue


            # 获取群名片和昵称
            card = member.get('card', '')
            nickname = member.get('nickname', '')

            # 解析成员信息
            student_id, major, name = self.parse_member_info(card, nickname)

            # 如果无法解析出完整信息，标记为解析失败
            if not all([student_id, major, name]):
                display_info = card or nickname or f"QQ:{user_id}"
                parse_failed.append((user_id, display_info))
                continue

            if major in ['助教', '围观'] and str(group_id) not in DETAIL_WHITELIST_FILES:
                continue

            # 检查是否在选课名单中（必须学号完全匹配）
            if student_id not in valid_student_ids:
                not_in_list.append((user_id, f"{student_id}-{major}-{name}"))
                continue

            # 学号存在，获取名单中的正确信息
            correct_major, correct_name = full_info[student_id]

            # 检查三项信息是否完全匹配
            mismatches = []
            if correct_major != "major":
                if major != correct_major:
                    major_mismatch.append((user_id, student_id, name, major, correct_major))
                    mismatches.append("专业")

            if name != correct_name:
                name_mismatch.append((user_id, student_id, major, name, correct_name))
                mismatches.append("姓名")

            # 注意：这里不会有学号不匹配的情况，因为已经通过学号找到了记录

        violators = {}
        for user_id, display_info in parse_failed:
            violators[str(user_id)] = f"群名片格式无法解析: {display_info}"
        for user_id, display_info in not_in_list:
            violators[str(user_id)] = f"不在选课名单中: {display_info}"
        for user_id, student_id, name, current_major, correct_major in major_mismatch:
            violators[str(user_id)] = f"专业不匹配: 群名片={current_major}, 应为={correct_major}"
        for user_id, student_id, major, current_name, correct_name in name_mismatch:
            violators[str(user_id)] = f"姓名不匹配: 群名片={current_name}, 应为={correct_name}"

        if not violators:
            await self.send_message(group_id, "所有非管理员成员信息完全匹配选课名单")
            return {}

        # 分类发送结果消息
        messages_to_send = []

        # 1. 无法解析群名片格式的成员
        if parse_failed:
            message_parts = [f"以下 {len(parse_failed)} 人群名片格式无法解析:"]
            for user_id, display_info in parse_failed:
                message_parts.append(f"[CQ:at,qq={user_id}] {display_info}")
            message_parts.append("请使用格式：学号-专业-姓名")
            messages_to_send.append("\n".join(message_parts))

        # 2. 完全不在名单中的成员
        if not_in_list:
            message_parts = [f"以下 {len(not_in_list)} 人不在选课名单中:"]
            for user_id, display_info in not_in_list:
                message_parts.append(f"[CQ:at,qq={user_id}] {display_info}")
            messages_to_send.append("\n".join(message_parts))

        # 3. 专业不匹配的成员
        if major_mismatch:
            message_parts = [f"以下 {len(major_mismatch)} 人专业不匹配:"]
            for user_id, student_id, name, current_major, correct_major in major_mismatch:
                message_parts.append(f"[CQ:at,qq={user_id}] {name}({student_id})")
                message_parts.append(f"  群名片专业: {current_major}")
            messages_to_send.append("\n".join(message_parts))

        # 4. 姓名不匹配的成员
        if name_mismatch:
            message_parts = [f"以下 {len(name_mismatch)} 人姓名不匹配:"]
            for user_id, student_id, major, current_name, correct_name in name_mismatch:
                message_parts.append(f"[CQ:at,qq={user_id}] {student_id}({major})")
                message_parts.append(f"  群名片姓名: {current_name}")
            messages_to_send.append("\n".join(message_parts))

        # 发送消息（处理长消息分割）
        for message in messages_to_send:
            if len(message) > 1500:  # 消息太长时分批发送
                lines = message.split('\n')
                current_batch = [lines[0]]  # 保留标题

                for line in lines[1:]:
                    if len('\n'.join(current_batch + [line])) > 1400:
                        await self.send_message(group_id, '\n'.join(current_batch))
                        current_batch = [line]
                    else:
                        current_batch.append(line)

                if current_batch:
                    await self.send_message(group_id, '\n'.join(current_batch))
            else:
                await self.send_message(group_id, message)

        self.logger.info(
            f"群 {group_id} detail检查完成 - 解析失败:{len(parse_failed)}, 不在名单:{len(not_in_list)}, 专业不匹配:{len(major_mismatch)}, 姓名不匹配:{len(name_mismatch)}")
        return violators

    async def run(self):
        """运行机器人"""
        self.logger.info("Nina机器人启动中...")

        # 连接WebSocket
        if not await self.connect_websocket():
            self.logger.error("无法连接到NapCat，请检查配置")
            return

        # 发送启动通知
        await self.send_startup_notification()

        # 启动定期清理任务
        cleanup_task = asyncio.create_task(self.periodic_cache_cleanup())

        self.running = True
        self.logger.info("Nina机器人已启动，等待消息...")

        exit_exception = None
        try:
            async for message in self.ws:
                if not self.running:
                    break
                try:
                    data = json.loads(message)
                    await self.handle_message(data)
                except json.JSONDecodeError:
                    self.logger.warning(f"无法解析消息: {message}")

        except websockets.exceptions.ConnectionClosed:
            self.logger.warning("WebSocket连接已关闭")
            exit_exception = None  # WebSocket正常关闭，不记录为异常
        except Exception as e:
            self.logger.error(f"运行时出错: {e}")
            exit_exception = e  # ← 捕获异常对象
        finally:
            cleanup_task.cancel()
            # 记录异常（在 cleanup 之前）
            if exit_exception:
                try:
                    exit_reason = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 异常: {type(exit_exception).__name__}: {str(exit_exception)}"
                    os.makedirs(os.path.dirname(EXIT_LOG_FILE), exist_ok=True)  # 确保目录存在
                    with open(EXIT_LOG_FILE, 'w', encoding='utf-8') as f:
                        f.write(exit_reason)
                    self.last_exit_reason = exit_reason
                    self.logger.info(f"异常原因已记录: {exit_reason}")
                except Exception as write_err:
                    self.logger.error(f"写入异常日志失败: {write_err}")
            await self.cleanup()

    async def cleanup(self):
        """清理资源"""
        self.running = False
        if self.ws:
            try:
                await self.ws.close()
            except Exception as e:
                self.logger.debug(f"关闭WebSocket时出错（可能已关闭）: {e}")
        # 关闭 Coze 客户端（如果存在）
        try:
            if getattr(self, "coze", None) is not None:
                aclose = getattr(self.coze, "aclose", None)
                if callable(aclose):
                    await self.coze.aclose()
                    self.logger.info("Coze client 已关闭")
        except Exception as e:
            self.logger.warning(f"关闭 Coze 客户端时出错: {e}")

        # 最后一次缓存清理
        await self.smart_cache_cleanup()
        self.logger.info("Nina机器人已停止")


async def main():
    """主函数"""
    bot = NinaBot()
    while True:
        try:
            await bot.run()
        except KeyboardInterrupt:
            bot.logger.info("收到停止信号，正在退出...")
            break

        except Exception as e:
            bot.logger.error(f"机器人异常退出: {e}")
            # 也在 main 中记录一次，作为备份
            try:
                exit_reason = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 主程序异常: {type(e).__name__}: {str(e)}"
                with open(EXIT_LOG_FILE, 'w', encoding='utf-8') as f:
                    f.write(exit_reason)
            except:
                pass
            bot.logger.info("5秒后尝试重新连接...")
            await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())

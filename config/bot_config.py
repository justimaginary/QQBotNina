# -*- coding: utf-8 -*-
"""
Nina QQ机器人配置文件 - 包含群名片检查配置（允许班级为卓XX，或助教/围观）
"""

# NapCat连接配置
NAPCAT_WS_URL = "ws://127.0.0.1:3001/"
NAPCAT_HTTP_URL = "http://127.0.0.1:3000"

# 机器人QQ号
BOT_QQ = "123456789"  # 示例

# 管理员QQ
ADMIN_QQ = "123456789"  # 示例

# 群组白名单（可选，如果为空则所有群都生效）
ALLOWED_GROUPS = [
    "123456789"  # 示例
]

# 专业名单：
major = []

# detail基本内容
DETAIL_GROUPS_AI = "nameList/AI拔.txt"
DETAIL_GROUPS_ZHUO = "nameList/卓越+领军.txt"
DETAIL_GROUPS_JIA = "nameList/嘉大类.txt"
DETAIL_GROUPS_TEST = "nameList/test.txt"
DETAIL_GROUPS_OOP = "nameList/oop.txt"

# 群聊与对应文件的映射
DETAIL_GROUP_MAPPING = {
    "123456789": DETAIL_GROUPS_AI  # 示例
}

# 实名单 CSV（列顺序：QQ号, 学号, 姓名）
REALNAME_CSV_FILE = "nameList/trueName.csv"  # 路径按实际放置位置改

# detail白名单
DETAIL_ALLOWED_USER = {

}
# detail oop白名单：群号 -> CSV文件路径
DETAIL_WHITELIST_FILES = {
    # "123456789": "nameList/oopWhiteList.csv",  # 替换为实际群号和文件路径
}

# 允许执行 kick 的白名单 QQ（字符串或数字都可，但代码中以字符串比较）
KICK_ALLOWED_USER = [
    # 示例：把特定管理员/机器人号放进来
]

# cards要检查的群（字符串形式）：
CHECK_GROUPS = [
    "123456789"  # 示例
]

# 允许检查cards的管理员群
CHECK_ADMIN_GROUPS_ID = "123456789"  # 示例

# 欢乐群
GROUP_HAPPY = "123456789"  # 示例
# 嘉定高程
GROUP_GAOCHENG = "123456789"  # 示例
# oop
GROUP_OOP = "123456789"  # 示例
# 卓班高程
GROUP_ZHUO = "123456789"  # 示例
# AI拔高程
GROUP_AIB = "123456789"  # 示例

# 跳过的老师
TEACHER_ID = {
    "123456789"  # 示例
}
# 禁言时间配置（小时）
MUTE_UNTIL_HOUR = 5  # 第二天早上5点解除禁言

# 日志配置
LOG_FILE = "logs/nina_bot.log"
API_LOG_FILE = "logs/nina_bot_api.log"
EXIT_LOG_FILE = "logs/nina_bot_exit.log"
LOG_LEVEL = "INFO"

# 功能开关（运行时可由 @Nina 切换）
FEATURES = {
    "mute": True,  # 禁言功能
    "repeat": True,  # 复读功能
    "greeting": True,  # 问候功能
    "notification": True,  # 通知功能
    "name_check": False,  # 群名片格式检查（默认关闭）
    "wink": True  # 戳一戳
}
# 帮助功能群黑名单
HELP_BAN_GROUP_ID = {
    "123456789"  # 示例
}

# 统计功能群黑名单
STATE_BAN_GROUP_ID = {
    "123456789"  # 示例
}

# 缓存功能群黑名单
CACHE_BAN_GROUP_ID = {
    "123456789"  # 示例
}

# 复读功能群黑名单
REPEAT_BAN_GROUP_ID = {
    "123456789"  # 示例
}

ALLOW_REPEAT_USER_ID = {
    "123456789"  # 示例
}

# 问候功能群黑名单
GREETING_BAN_GROUP_ID = {
    "123456789"  # 示例
}

# 戳一戳功能群黑名单
WINK_BAN_GROUP_ID = {
    "123456789"  # 示例
}
# AI ask黑名单
ASK_BAN_GROUP_ID = {
    "123456789"  # 示例
}

COZE_API_TOKEN = "123456789"  # 示例
COZE_WORKFLOW_ID = "123456789"  # 示例
COZE_API_BASE = "https://api.coze.cn"

# 名片检查提示示例（用于生成提示语）
NAME_CHECK_EXAMPLES = {
    "ZHUO_example": "2550000-卓17-张三",
    "AI_example": "2550000-AI拔-张三",
    "LINGJUN_example": "2559999-领军-李四",
    "format_hint": "学号-班级-姓名（班级可为：卓XX，或特殊值：助教/围观；卓XX 中 XX 为两位数字，例如：卓01、卓17）",
    "rules": [
        "学号需是 7 位数字",
        "班级必须为“卓XX”（XX 为两位数字）或“助教”或“围观”",
        "三段必须用中划线 '-' 严格分隔"
    ]
}

# 消息模板（可按需调整）
MESSAGES = {
    "goodnight": "好哒~我来帮你关闭聊天模式，明早再聊哦！",
    "greeting": "你好呀！我是Nina~ 有什么可以帮你的吗？ ",
    "startup": "Nina机器人已上线！\n时间：{}",
    "recall_detected": "👀 哎呀，有人撤回了消息~",
    "help": """🤖 Nina的帮助菜单！
可用命令（在群内请 @Nina 后输入）：
- 开启花名检查 / 启用花名检查
- 关闭花名检查 / 禁用花名检查
- 检查花名 / 检查群名片 / 检查班级名片
- cards
（说明：班级字段支持“卓XX”或“助教”/“围观”）"""
}

# 问候语变体
GREETING_VARIANTS = ["你好", "hi", "hello", "嗨", "Hello", "Hi", "哈喽", "嘿", "你好呀", "哈罗"]
GOODNIGHT_VARIANTS = ["晚安", "goodnight", "good night", "Goodnight", "Good night", "睡觉", "睡了", "晚安啦"]
GOODMORNING_VARIANTS = ["早安", "早上好", "good morning", "Good morning", "早", "morning", "Morning", "早安呀",
                        "早上好呀"]
HELP_VARIANTS = ["帮助", "help", "Help", "菜单", "功能", "使用说明", "指令", "命令"]

# 拍屏检测配置
SCREENSHOT_DETECTION = {
    "enabled": False,
    "model_path": "./model/best_mobilenetv3_ft.pth",
    "confidence_threshold": 0.70,  # 置信度阈值
    "target_groups": ["123456789"],  # 需要检测的群列表，示例
    "warning_message": "检测到拍屏行为，非特殊情况，提问请使用截图。（如有误报可忽略本提示）"
}

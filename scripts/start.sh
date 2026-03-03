#!/bin/bash

# Nina QQ机器人启动脚本

# 获取脚本所在目录的上级目录作为项目根目录
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

echo "🤖 Nina QQ机器人启动脚本"
echo "项目目录: $PROJECT_DIR"

# 检查Docker是否运行
if ! docker info >/dev/null 2>&1; then
    echo "❌ Docker未运行，正在启动Docker..."
    open -a Docker
    echo "⏳ 等待Docker启动..."
    
    # 等待Docker启动
    timeout=60
    while ! docker info >/dev/null 2>&1 && [ $timeout -gt 0 ]; do
        sleep 2
        timeout=$((timeout-2))
        echo -n "."
    done
    echo
    
    if ! docker info >/dev/null 2>&1; then
        echo "❌ Docker启动失败，请手动启动Docker Desktop"
        exit 1
    fi
    echo "✅ Docker已启动"
fi

# 检查NapCat容器是否运行
if ! docker ps | grep -q napcat; then
    echo "🔄 启动NapCat容器..."
    if ! docker start napcat >/dev/null 2>&1; then
        echo "❌ NapCat容器启动失败，请检查容器是否存在"
        exit 1
    fi
    
    echo "⏳ 等待NapCat启动完成..."
    sleep 10
    
    # 验证端口是否可访问
    timeout=30
    while ! curl -s http://localhost:3000 >/dev/null 2>&1 && [ $timeout -gt 0 ]; do
        sleep 2
        timeout=$((timeout-2))
        echo -n "."
    done
    echo
fi

# 检查NapCat状态
if docker ps | grep -q napcat; then
    echo "✅ NapCat容器运行正常"
else
    echo "❌ NapCat容器未运行，请检查容器状态"
    exit 1
fi

# 激活虚拟环境
if [ -f "venv/bin/activate" ]; then
    source venv/bin/activate
    echo "✅ 虚拟环境已激活"
else
    echo "❌ 虚拟环境不存在，请先创建虚拟环境"
    exit 1
fi

# 检查配置文件
if [ ! -f "config/bot_config.py" ]; then
    echo "❌ 配置文件不存在: config/bot_config.py"
    exit 1
fi

# 启动机器人
echo " 启动Nina机器人..."
python nina_bot.py

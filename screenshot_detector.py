import torch
from torchvision import transforms, models
import torch.nn as nn
from PIL import Image
import asyncio
import aiohttp
import io
import base64


class ScreenshotDetector:
    def __init__(self, model_path, confidence_threshold=0.85):
        self.model_path = model_path
        self.confidence_threshold = confidence_threshold
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = None
        self.class_names = ['other', 'paiPing']
        self._load_model()

    def _load_model(self):
        # 1 构建 backbone：优先使用 weights=None（替代 pretrained=False）
        #    对于旧版 torchvision（没有 weights 参数），回退到 pretrained=False
        try:
            model = models.mobilenet_v3_large(weights=None)
        except TypeError:
            # 兼容旧 torchvision 版本
            model = models.mobilenet_v3_large(pretrained=False)

        # 2 读取 checkpoint（先不直接载入到模型）
        checkpoint = torch.load(self.model_path, map_location=self.device)

        # 3 根据 checkpoint 尝试确定输出类别数量
        if isinstance(checkpoint, dict):
            if 'class_names' in checkpoint and checkpoint['class_names']:
                desired_out = len(checkpoint['class_names'])
                self.class_names = checkpoint['class_names']
            elif 'num_classes' in checkpoint:
                desired_out = int(checkpoint['num_classes'])
            else:
                # fallback：默认 2
                desired_out = len(self.class_names)
        else:
            # checkpoint 可能是直接的 state_dict（Tensor keyed dict），使用默认 2
            desired_out = len(self.class_names)

        # 4 动态取 mobilenet 原 classifier 的输入特征数，避免硬编码 960
        in_features = None
        try:
            first_layer = model.classifier[0]
            in_features = getattr(first_layer, 'in_features', None)
        except Exception:
            in_features = None

        if in_features is None:
            # 最后兜底（历史上 mobilenet_v3_large 通常是 960，但保留兜底值）
            in_features = 960

        # 5 构建新的 classifier（输出维度为 desired_out）
        model.classifier = nn.Sequential(
            nn.Linear(in_features, 256),
            nn.ReLU(inplace=True),
            nn.Dropout(0.5),
            nn.Linear(256, desired_out)
        )

        # 6 尝试加载权重：支持 checkpoint 包含 'model_state_dict' 或直接 state_dict
        try:
            if isinstance(checkpoint, dict) and 'model_state_dict' in checkpoint:
                model.load_state_dict(checkpoint['model_state_dict'])
            elif isinstance(checkpoint, dict) and 'state_dict' in checkpoint:
                # 有时 checkpoint 使用 'state_dict' 键
                model.load_state_dict(checkpoint['state_dict'])
            elif isinstance(checkpoint, dict):
                # 也可能是直接就是 state_dict（key 为 param names）
                # 如果上面都没命中，尝试直接载入整个 dict
                try:
                    model.load_state_dict(checkpoint)
                except Exception:
                    # 可能 checkpoint 是包含额外元数据的 dict，但没有显式 key 名称
                    pass
            else:
                # checkpoint 不是 dict，直接尝试作为 state_dict
                model.load_state_dict(checkpoint)
        except Exception as e:
            # 如果因形状不匹配导致加载失败，尝试使用 strict=False（允许部分加载）
            try:
                if isinstance(checkpoint, dict) and 'model_state_dict' in checkpoint:
                    model.load_state_dict(checkpoint['model_state_dict'], strict=False)
                elif isinstance(checkpoint, dict):
                    model.load_state_dict(checkpoint, strict=False)
                else:
                    model.load_state_dict(checkpoint, strict=False)
                print("注意：权重加载时检测到尺寸不完全匹配，已使用 strict=False 部分加载（可能是分类器头不匹配）:", e)
            except Exception as e2:
                # 最终兜底：打印错误并继续（模型将以随机初始化的分类头继续）
                print("加载模型权重失败，将使用当前模型结构（随机初始化）。错误：", e2)

        # 7 移到设备并设置 eval 模式
        model.to(self.device)
        model.eval()
        self.model = model

    def _preprocess_image(self, image):
        transform = transforms.Compose([
            transforms.Resize((256, 256)),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
        ])
        return transform(image).unsqueeze(0)

    async def detect_screenshot(self, image_data):
        """检测是否为拍屏图片"""
        try:
            # 处理不同格式的图片数据
            if isinstance(image_data, str) and image_data.startswith('base64://'):
                image_bytes = base64.b64decode(image_data[9:])
                image = Image.open(io.BytesIO(image_bytes)).convert('RGB')
            elif isinstance(image_data, str) and (image_data.startswith('http') or image_data.startswith('file://')):
                # 从URL或文件路径加载图片
                if image_data.startswith('http'):
                    async with aiohttp.ClientSession() as session:
                        async with session.get(image_data) as response:
                            image_bytes = await response.read()
                            image = Image.open(io.BytesIO(image_bytes)).convert('RGB')
                else:
                    image = Image.open(image_data.replace('file://', '')).convert('RGB')
            else:
                return False, 0.0

            # 预处理和推理
            image_tensor = self._preprocess_image(image).to(self.device)

            with torch.no_grad():
                outputs = self.model(image_tensor)
                probabilities = torch.softmax(outputs, dim=1)
                predicted_idx = torch.argmax(probabilities, dim=1).item()
                confidence = probabilities[0][predicted_idx].item()

            # 判断是否为拍屏
            is_screenshot = (predicted_idx == 1 and confidence >= self.confidence_threshold)

            return is_screenshot, confidence

        except Exception as e:
            print(f"图片检测错误: {e}")
            return False, 0.0

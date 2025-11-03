"""
user_system 应用的视图
"""
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate
from .serializers import (
    UserRegisterSerializer, 
    UserLoginSerializer, 
    DeviceBindSerializer,
    DictionarySerializer,
    DictWordDetailSerializer
)
from .models import User, Dictionary, DictWordMeaning


@api_view(['POST'])
@permission_classes([AllowAny])
def register(request):
    """
    用户注册
    
    请求体:
    {
        "username": "string",
        "password": "string",
        "password_confirmed": "string"
    }
    
    成功响应:
    {
        "message": "注册成功",
        "user": {
            "id": "uuid",
            "username": "string"
        },
        "tokens": {
            "access": "string",
            "refresh": "string"
        }
    }
    """
    serializer = UserRegisterSerializer(data=request.data)
    
    if serializer.is_valid():
        user = serializer.save()
        
        # 生成 JWT token
        refresh = RefreshToken.for_user(user)
        
        return Response({
            "message": "注册成功",
            "user": {
                "id": str(user.id),
                "username": user.username
            },
            "tokens": {
                "access": str(refresh.access_token),
                "refresh": str(refresh)
            }
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([AllowAny])
def login(request):
    """
    用户登录
    
    请求体:
    {
        "username": "string",
        "password": "string"
    }
    
    成功响应:
    {
        "message": "登录成功",
        "user": {
            "id": "uuid",
            "username": "string"
        },
        "tokens": {
            "access": "string",
            "refresh": "string"
        }
    }
    """
    serializer = UserLoginSerializer(data=request.data)
    
    if serializer.is_valid():
        username = serializer.validated_data['username']
        password = serializer.validated_data['password']
        
        user = authenticate(username=username, password=password)
        
        if user is not None:
            if user.is_active:
                # 生成 JWT token
                refresh = RefreshToken.for_user(user)
                
                return Response({
                    "message": "登录成功",
                    "user": {
                        "id": str(user.id),
                        "username": user.username
                    },
                    "tokens": {
                        "access": str(refresh.access_token),
                        "refresh": str(refresh)
                    }
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    "error": "账户已被禁用"
                }, status=status.HTTP_403_FORBIDDEN)
        else:
            return Response({
                "error": "用户名或密码错误"
            }, status=status.HTTP_401_UNAUTHORIZED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def logout(request):
    """
    用户登出
    
    需要 Bearer Token 认证
    
    成功响应:
    {
        "message": "登出成功"
    }
    """
    try:
        refresh_token = request.data.get("refresh_token")
        
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                # 尝试将token加入黑名单（如果安装了token_blacklist）
                try:
                    token.blacklist()
                except AttributeError:
                    # 如果未安装token_blacklist，跳过黑名单操作
                    pass
            except Exception:
                # refresh_token无效，但不影响登出操作
                pass
        
        return Response({
            "message": "登出成功"
        }, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({
            "error": "登出失败",
            "detail": str(e)
        }, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def bind_device(request):
    """
    绑定设备ID
    
    需要 Bearer Token 认证
    
    请求体:
    {
        "device_id": "string"
    }
    
    成功响应:
    {
        "message": "设备绑定成功",
        "user": {
            "id": "uuid",
            "username": "string",
            "device_id": "string"
        }
    }
    """
    serializer = DeviceBindSerializer(data=request.data)
    
    if serializer.is_valid():
        user = request.user
        device_id = serializer.validated_data['device_id']
        
        # 检查device_id是否已被其他用户使用
        if User.objects.filter(device_id=device_id).exclude(id=user.id).exists():
            return Response({
                "error": "该设备已被其他用户绑定"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # 绑定device_id
        user.device_id = device_id
        user.save()
        
        return Response({
            "message": "设备绑定成功",
            "user": {
                "id": str(user.id),
                "username": user.username,
                "device_id": user.device_id
            }
        }, status=status.HTTP_200_OK)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_dictionaries(request):
    """
    获取所有字典列表
    
    需要 Bearer Token 认证
    
    响应示例:
    [
        {
            "dict_name": "string",
            "dict_num": 0,
            "cover_url": "string",
            "description": "string",
            "level": "string"
        },
        ...
    ]
    """
    dictionaries = Dictionary.objects.all()
    serializer = DictionarySerializer(dictionaries, many=True)
    
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_dictionary_words(request, dict_id):
    """
    获取指定字典的所有单词详情
    
    需要 Bearer Token 认证
    
    路径参数:
    - dict_id: 字典ID
    
    响应示例:
    [
        {
            "word": "apple",
            "part_of_speech": "n.",
            "chinese_translation": "苹果",
            "sort_order": 1
        },
        {
            "word": "apple",
            "part_of_speech": "v.",
            "chinese_translation": "指控",
            "sort_order": 2
        },
        ...
    ]
    """
    try:
        # 验证字典是否存在
        dictionary = Dictionary.objects.get(id=dict_id)
    except Dictionary.DoesNotExist:
        return Response({
            "error": "字典不存在"
        }, status=status.HTTP_404_NOT_FOUND)
    
    # 查询该字典的所有关键单词释义（is_key_meaning=True）
    dict_word_meanings = DictWordMeaning.objects.filter(
        dictionary_id=dict_id,
        is_key_meaning=True
    ).select_related('word', 'meaning').order_by('sort_order')
    
    serializer = DictWordDetailSerializer(dict_word_meanings, many=True)
    
    return Response(serializer.data, status=status.HTTP_200_OK)

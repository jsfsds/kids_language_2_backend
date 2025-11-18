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
    DictWordDetailSerializer,
    StudyPlanSelectSerializer,
    StudyPlanDeleteSerializer,
    StudyPlanProgressSerializer
)
from .models import User, Dictionary, DictWordMeaning, UserStudyPlan, UserOngoingPlan
from .utils import update_learned_percentage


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
                "username": user.username,
                "device_id": user.device_id or None,
                "island_type": user.island_type or None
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
                        "username": user.username,
                        "device_id": user.device_id or None,
                        "island_type": user.island_type or None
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


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_current_user(request):
    """
    获取当前用户信息
    
    需要 Bearer Token 认证
    
    成功响应:
    {
        "id": "uuid",
        "username": "string",
        "device_id": "string" | null,
        "island_type": "string" | null
    }
    """
    user = request.user
    return Response({
        "id": str(user.id),
        "username": user.username,
        "device_id": user.device_id or None,
        "island_type": user.island_type or None
    }, status=status.HTTP_200_OK)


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
    
    # 按word_id分组，合并同一单词的不同含义
    words_dict = {}
    for dwm in dict_word_meanings:
        word_id = dwm.word.id
        word_text = dwm.word.words
        
        if word_id not in words_dict:
            words_dict[word_id] = {
                'word': word_text,
                'meanings': []
            }
        
        words_dict[word_id]['meanings'].append({
            'part_of_speech': dwm.meaning.part_of_speech,
            'chinese_translation': dwm.meaning.chinese_translation,
            'sort_order': dwm.sort_order
        })
    
    # 转换为列表格式
    result = list(words_dict.values())
    
    # 使用序列化器验证数据格式
    serializer = DictWordDetailSerializer(result, many=True)
    
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def select_study_plan(request):
    """
    选择/切换学习计划
    
    需要 Bearer Token 认证
    
    请求体:
    {
        "dict_id": 1
    }
    
    成功响应:
    {
        "message": "学习计划已激活" 或 "学习计划已创建并激活",
        "plan": {
            "id": 1,
            "dict_id": 1,
            "dict_name": "string",
            "is_activated": true,
            "learned_percentage": "0.00"
        }
    }
    """
    serializer = StudyPlanSelectSerializer(data=request.data)
    
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    user = request.user
    dict_id = serializer.validated_data['dict_id']
    
    # 验证字典是否存在
    try:
        dictionary = Dictionary.objects.get(id=dict_id)
    except Dictionary.DoesNotExist:
        return Response({
            "error": "字典不存在"
        }, status=status.HTTP_404_NOT_FOUND)
    
    # 检查是否已有该学习计划
    study_plan, created = UserStudyPlan.objects.get_or_create(
        user=user,
        dictionary=dictionary,
        defaults={
            'learned_percentage': 0.00,
            'is_activated': True
        }
    )
    
    # 将该用户的其他计划设为非激活（无论是新建还是已有计划）
    UserStudyPlan.objects.filter(user=user).exclude(id=study_plan.id).update(is_activated=False)
    
    if created:
        # 新创建的计划，需要写入user_ongoing_plan
        # 查询该字典的所有关键单词释义（is_key_meaning=True）
        dict_word_meanings = DictWordMeaning.objects.filter(
            dictionary_id=dict_id,
            is_key_meaning=True
        ).select_related('word', 'meaning')
        
        # 批量创建user_ongoing_plan记录
        ongoing_plans = []
        for dwm in dict_word_meanings:
            ongoing_plans.append(
                UserOngoingPlan(
                    user=user,
                    plan=study_plan,
                    words=dwm.word.words,
                    part_of_speech=dwm.meaning.part_of_speech,
                    chinese_translation=dwm.meaning.chinese_translation,
                    is_learned=False,
                    is_reviewed=False,
                    reviewed_typed=0
                )
            )
        
        # 批量插入
        UserOngoingPlan.objects.bulk_create(ongoing_plans)
        
        message = "学习计划已创建并激活"
    else:
        # 已有计划，切换激活状态
        # 激活当前计划
        study_plan.is_activated = True
        study_plan.save()
        
        message = "学习计划已激活"
    
    return Response({
        "message": message,
        "plan": {
            "id": study_plan.id,
            "dict_id": dictionary.id,
            "dict_name": dictionary.dict_name,
            "is_activated": study_plan.is_activated,
            "learned_percentage": str(study_plan.learned_percentage)
        }
    }, status=status.HTTP_200_OK)


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def delete_study_plan(request):
    """
    删除学习计划
    
    需要 Bearer Token 认证
    
    请求体:
    {
        "plan_id": 1
    }
    
    成功响应:
    {
        "message": "学习计划已删除"
    }
    """
    serializer = StudyPlanDeleteSerializer(data=request.data)
    
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    user = request.user
    plan_id = serializer.validated_data['plan_id']
    
    # 验证学习计划是否存在且属于当前用户
    try:
        study_plan = UserStudyPlan.objects.get(id=plan_id, user=user)
    except UserStudyPlan.DoesNotExist:
        return Response({
            "error": "学习计划不存在或无权访问"
        }, status=status.HTTP_404_NOT_FOUND)
    
    # 删除user_ongoing_plan中该计划的所有单词记录
    UserOngoingPlan.objects.filter(plan_id=plan_id).delete()
    
    # 删除学习计划
    study_plan.delete()
    
    return Response({
        "message": "学习计划已删除"
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_study_plan_progress(request):
    """
    查看学习计划进度
    
    需要 Bearer Token 认证
    
    查询参数:
    - plan_id: 学习计划ID（必需）
    
    响应示例:
    {
        "plan": {
            "id": 1,
            "dict_id": 1,
            "dict_name": "基础英语词汇",
            "learned_percentage": "25.50"
        },
        "words": [
            {
                "word": "orange",
                "meanings": [
                    {
                        "part_of_speech": "noun",
                        "chinese_translation": "橙子",
                        "is_learned": true,
                        "is_reviewed": false
                    },
                    {
                        "part_of_speech": "adjective",
                        "chinese_translation": "橙色的",
                        "is_learned": false,
                        "is_reviewed": false
                    }
                ]
            },
            {
                "word": "book",
                "meanings": [
                    {
                        "part_of_speech": "n.",
                        "chinese_translation": "书",
                        "is_learned": true,
                        "is_reviewed": true
                    }
                ]
            }
        ]
    }
    """
    plan_id = request.query_params.get('plan_id')
    
    if not plan_id:
        return Response({
            "error": "plan_id参数必需"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        plan_id = int(plan_id)
    except ValueError:
        return Response({
            "error": "plan_id必须是整数"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    user = request.user
    
    # 验证学习计划是否存在且属于当前用户
    try:
        study_plan = UserStudyPlan.objects.select_related('dictionary').get(id=plan_id, user=user)
    except UserStudyPlan.DoesNotExist:
        return Response({
            "error": "学习计划不存在或无权访问"
        }, status=status.HTTP_404_NOT_FOUND)
    
    # 查询该计划的所有单词记录
    ongoing_plans = UserOngoingPlan.objects.filter(plan_id=plan_id).order_by('words', 'part_of_speech')
    
    # 按word分组，合并同一单词的不同含义
    words_dict = {}
    for op in ongoing_plans:
        word_text = op.words
        
        if word_text not in words_dict:
            words_dict[word_text] = {
                'word': word_text,
                'meanings': []
            }
        
        words_dict[word_text]['meanings'].append({
            'part_of_speech': op.part_of_speech,
            'chinese_translation': op.chinese_translation,
            'is_learned': op.is_learned,
            'is_reviewed': op.is_reviewed
        })
    
    # 转换为列表格式
    words_list = list(words_dict.values())
    
    # 使用序列化器验证数据格式
    words_serializer = StudyPlanProgressSerializer(words_list, many=True)
    
    return Response({
        "plan": {
            "id": study_plan.id,
            "dict_id": study_plan.dictionary.id,
            "dict_name": study_plan.dictionary.dict_name,
            "learned_percentage": str(study_plan.learned_percentage)
        },
        "words": words_serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def update_learned_percentage_view(request):
    """
    更新当前用户所有学习计划的 learned_percentage
    
    需要 Bearer Token 认证
    
    成功响应:
    {
        "message": "学习进度已更新",
        "updated_plans": 2
    }
    """
    user = request.user
    
    try:
        # 更新该用户的所有学习计划
        updated_count = update_learned_percentage(user_id=user.id)
        
        return Response({
            "message": "学习进度已更新",
            "updated_plans": updated_count
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "error": "更新学习进度失败",
            "detail": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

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
from .models import User, Dictionary, DictWordMeaning, DictIsland, UserStudyPlan, UserOngoingPlan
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
                "island_type": user.island_type or None,
                "device_battery": float(user.device_battery) if user.device_battery is not None else None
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
                        "island_type": user.island_type or None,
                        "device_battery": float(user.device_battery) if user.device_battery is not None else None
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
        "island_type": user.island_type or None,
        "device_battery": float(user.device_battery) if user.device_battery is not None else None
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
    
    # 查询该字典的所有单词释义
    dict_word_meanings = DictWordMeaning.objects.filter(
        dictionary_id=dict_id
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


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_dictionary_island_words(request, dict_id):
    """
    获取指定字典各岛屿的单词详情
    
    需要 Bearer Token 认证
    
    路径参数:
    - dict_id: 字典ID
    
    响应示例:
    [
        {
            "island_inner_id": 1,
            "words": [
                {
                    "word": "apple",
                    "meanings": [
                        {
                            "part_of_speech": "n.",
                            "chinese_translation": "苹果",
                            "sort_order": 1
                        }
                    ]
                }
            ]
        },
        {
            "island_inner_id": 2,
            "words": [...]
        }
    ]
    
    说明:
    - 只返回 dict_island 表中已有的单词（已分配到岛屿的单词）
    - 如果某个岛屿还未分配单词，则不会出现在结果中
    """
    try:
        # 验证字典是否存在
        dictionary = Dictionary.objects.get(id=dict_id)
    except Dictionary.DoesNotExist:
        return Response({
            "error": "字典不存在"
        }, status=status.HTTP_404_NOT_FOUND)
    
    # 查询该字典在 dict_island 中已分配的所有单词
    # 关联查询：dict_island -> dict_word_meaning -> word, meaning
    island_entries = DictIsland.objects.filter(
        dictionary_id=dict_id
    ).select_related(
        'dict_word_meaning__word',
        'dict_word_meaning__meaning'
    ).order_by('island_inner_id', 'dict_word_meaning__sort_order')
    
    # 按 island_inner_id 分组，再按 word 分组
    islands_dict = {}
    for entry in island_entries:
        island_id = entry.island_inner_id
        dwm = entry.dict_word_meaning
        word_id = dwm.word.id
        word_text = dwm.word.words
        
        # 初始化岛屿
        if island_id not in islands_dict:
            islands_dict[island_id] = {
                'island_inner_id': island_id,
                'words_dict': {}
            }
        
        # 初始化单词
        if word_id not in islands_dict[island_id]['words_dict']:
            islands_dict[island_id]['words_dict'][word_id] = {
                'word': word_text,
                'meanings': []
            }
        
        # 添加释义
        islands_dict[island_id]['words_dict'][word_id]['meanings'].append({
            'part_of_speech': dwm.meaning.part_of_speech,
            'chinese_translation': dwm.meaning.chinese_translation,
            'sort_order': dwm.sort_order
        })
    
    # 转换为最终格式
    result = []
    for island_id in sorted(islands_dict.keys()):
        island_data = islands_dict[island_id]
        result.append({
            'island_inner_id': island_data['island_inner_id'],
            'words': list(island_data['words_dict'].values())
        })
    
    return Response(result, status=status.HTTP_200_OK)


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
        "dict_id": 1,
        "dict_name": "string",
        "island_num": 5,
        "plans": [
            {
                "id": 1,
                "island_inner_id": 1,
                "is_activated": true,
                "is_locked": true,
                "learned_percentage": "0.00"
            },
            ...
        ]
    }
    
    说明:
    - 创建时会为该字典的每个岛屿创建一条学习计划记录
    - 只有 dict_island 表中已有的岛屿才会被创建
    - 激活时会激活该字典的所有岛屿计划，取消激活其他字典的计划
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
    
    # 检查是否已有该字典的学习计划
    existing_plans = UserStudyPlan.objects.filter(user=user, dictionary=dictionary)
    
    if existing_plans.exists():
        # 已有计划，激活该字典的所有计划
        existing_plans.update(is_activated=True)
        
        # 取消激活其他字典的计划
        UserStudyPlan.objects.filter(user=user).exclude(dictionary=dictionary).update(is_activated=False)
        
        # 获取更新后的计划列表
        plans_data = list(existing_plans.order_by('island_inner_id').values(
            'id', 'island_inner_id', 'is_activated', 'is_locked', 'learned_percentage'
        ))
        
        # 转换 learned_percentage 为字符串
        for p in plans_data:
            p['learned_percentage'] = str(p['learned_percentage'])
        
        return Response({
            "message": "学习计划已激活",
            "dict_id": dictionary.id,
            "dict_name": dictionary.dict_name,
            "island_num": dictionary.island_num,
            "plans": plans_data
        }, status=status.HTTP_200_OK)
    
    # 新建计划
    # 查询该字典在 dict_island 中已有的岛屿（去重获取 island_inner_id）
    island_ids = DictIsland.objects.filter(
        dictionary_id=dict_id
    ).values_list('island_inner_id', flat=True).distinct().order_by('island_inner_id')
    
    if not island_ids:
        return Response({
            "error": "该字典尚未配置岛屿数据"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    # 取消激活其他字典的计划
    UserStudyPlan.objects.filter(user=user).update(is_activated=False)
    
    # 为每个岛屿创建学习计划记录
    # 第一个岛屿（island_inner_id 最小的）解锁，其他锁定
    island_ids_list = list(island_ids)
    first_island_id = min(island_ids_list) if island_ids_list else None
    
    study_plans = []
    for island_id in island_ids_list:
        study_plans.append(
            UserStudyPlan(
                user=user,
                dictionary=dictionary,
                island_inner_id=island_id,
                is_activated=True,
                is_locked=(island_id != first_island_id),  # 第一个岛屿解锁
                learned_percentage=0.00
            )
        )
    
    # 批量创建学习计划
    created_plans = UserStudyPlan.objects.bulk_create(study_plans)
    
    # 创建 plan_id 映射 (island_inner_id -> plan)
    plan_map = {p.island_inner_id: p for p in created_plans}
    
    # 查询该字典在 dict_island 中的所有单词
    island_entries = DictIsland.objects.filter(
        dictionary_id=dict_id
    ).select_related('dict_word_meaning__word', 'dict_word_meaning__meaning')
    
    # 批量创建 user_ongoing_plan 记录
    ongoing_plans = []
    for entry in island_entries:
        dwm = entry.dict_word_meaning
        plan = plan_map.get(entry.island_inner_id)
        if plan:
            ongoing_plans.append(
                UserOngoingPlan(
                    user=user,
                    plan=plan,
                    dict_island=entry,  # 外键指向 DictIsland 记录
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
    
    # 构建响应
    plans_data = [{
        'id': p.id,
        'island_inner_id': p.island_inner_id,
        'is_activated': p.is_activated,
        'is_locked': p.is_locked,
        'learned_percentage': str(p.learned_percentage)
    } for p in created_plans]
    
    return Response({
        "message": "学习计划已创建并激活",
        "dict_id": dictionary.id,
        "dict_name": dictionary.dict_name,
        "island_num": dictionary.island_num,
        "plans": plans_data
    }, status=status.HTTP_200_OK)


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def delete_study_plan(request):
    """
    删除学习计划（删除该字典的所有岛屿计划）
    
    需要 Bearer Token 认证
    
    请求体:
    {
        "dict_id": 1
    }
    
    成功响应:
    {
        "message": "学习计划已删除",
        "deleted_plans": 5
    }
    
    说明:
    - 会删除该用户该字典的所有岛屿学习计划
    - 同时删除关联的 user_ongoing_plan 记录
    """
    # 使用 dict_id 代替 plan_id
    dict_id = request.data.get('dict_id')
    
    if not dict_id:
        return Response({
            "error": "dict_id 参数必需"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        dict_id = int(dict_id)
    except ValueError:
        return Response({
            "error": "dict_id 必须是整数"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    user = request.user
    
    # 查询该用户该字典的所有学习计划
    study_plans = UserStudyPlan.objects.filter(user=user, dictionary_id=dict_id)
    
    if not study_plans.exists():
        return Response({
            "error": "学习计划不存在或无权访问"
        }, status=status.HTTP_404_NOT_FOUND)
    
    # 获取所有计划的 ID
    plan_ids = list(study_plans.values_list('id', flat=True))
    
    # 删除 user_ongoing_plan 中这些计划的所有单词记录
    UserOngoingPlan.objects.filter(plan_id__in=plan_ids).delete()
    
    # 删除学习计划
    deleted_count = study_plans.count()
    study_plans.delete()
    
    return Response({
        "message": "学习计划已删除",
        "deleted_plans": deleted_count
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_study_plan_progress(request):
    """
    查看学习计划进度（按岛屿分组）
    
    需要 Bearer Token 认证
    
    查询参数:
    - dict_id: 字典ID（必需）
    
    响应示例:
    {
        "dict_id": 1,
        "dict_name": "基础英语词汇",
        "island_num": 5,
        "islands": [
            {
                "island_inner_id": 1,
                "plan_id": 1,
                "is_activated": true,
                "is_locked": false,
                "learned_percentage": "50.00",
                "words": [
                    {
                        "word": "apple",
                        "meanings": [
                            {
                                "part_of_speech": "n.",
                                "chinese_translation": "苹果",
                                "is_learned": true,
                                "is_reviewed": false
                            }
                        ]
                    }
                ]
            },
            {
                "island_inner_id": 2,
                "plan_id": 2,
                "is_activated": true,
                "is_locked": true,
                "learned_percentage": "0.00",
                "words": [...]
            }
        ]
    }
    """
    dict_id = request.query_params.get('dict_id')
    
    if not dict_id:
        return Response({
            "error": "dict_id 参数必需"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        dict_id = int(dict_id)
    except ValueError:
        return Response({
            "error": "dict_id 必须是整数"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    user = request.user
    
    # 验证字典是否存在
    try:
        dictionary = Dictionary.objects.get(id=dict_id)
    except Dictionary.DoesNotExist:
        return Response({
            "error": "字典不存在"
        }, status=status.HTTP_404_NOT_FOUND)
    
    # 查询该用户该字典的所有学习计划
    study_plans = UserStudyPlan.objects.filter(
        user=user, 
        dictionary=dictionary
    ).order_by('island_inner_id')
    
    if not study_plans.exists():
        return Response({
            "error": "学习计划不存在，请先创建学习计划"
        }, status=status.HTTP_404_NOT_FOUND)
    
    # 构建 plan_id -> plan 映射
    plan_map = {p.id: p for p in study_plans}
    plan_ids = list(plan_map.keys())
    
    # 查询所有相关的 ongoing_plan 记录
    ongoing_plans = UserOngoingPlan.objects.filter(
        plan_id__in=plan_ids
    ).order_by('plan_id', 'words', 'part_of_speech')
    
    # 按 plan_id 分组，再按 word 分组
    islands_data = {}
    for plan in study_plans:
        islands_data[plan.id] = {
            'island_inner_id': plan.island_inner_id,
            'plan_id': plan.id,
            'is_activated': plan.is_activated,
            'is_locked': plan.is_locked,
            'learned_percentage': str(plan.learned_percentage),
            'words_dict': {}
        }
    
    for op in ongoing_plans:
        plan_id = op.plan_id
        word_text = op.words
        
        if plan_id not in islands_data:
            continue
        
        if word_text not in islands_data[plan_id]['words_dict']:
            islands_data[plan_id]['words_dict'][word_text] = {
                'word': word_text,
                'meanings': []
            }
        
        islands_data[plan_id]['words_dict'][word_text]['meanings'].append({
            'part_of_speech': op.part_of_speech,
            'chinese_translation': op.chinese_translation,
            'is_learned': op.is_learned,
            'is_reviewed': op.is_reviewed
        })
    
    # 转换为最终格式
    islands_list = []
    for plan_id in [p.id for p in study_plans]:  # 保持顺序
        island_data = islands_data[plan_id]
        islands_list.append({
            'island_inner_id': island_data['island_inner_id'],
            'plan_id': island_data['plan_id'],
            'is_activated': island_data['is_activated'],
            'is_locked': island_data['is_locked'],
            'learned_percentage': island_data['learned_percentage'],
            'words': list(island_data['words_dict'].values())
        })
    
    return Response({
        "dict_id": dictionary.id,
        "dict_name": dictionary.dict_name,
        "island_num": dictionary.island_num,
        "islands": islands_list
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

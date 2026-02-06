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
from .models import User, Dictionary, DictWordMeaning, DictChapter, UserStudyPlan, UserOngoingPlan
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
                "chapter_type": user.chapter_type or None,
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
                        "chapter_type": user.chapter_type or None,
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
        "chapter_type": "string" | null
    }
    """
    user = request.user
    return Response({
        "id": str(user.id),
        "username": user.username,
        "device_id": user.device_id or None,
        "chapter_type": user.chapter_type or None,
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
                try:
                    token.blacklist()
                except AttributeError:
                    pass
            except Exception:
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
            "id": 1,
            "dict_name": "string",
            "dict_num": 0,
            "cover_url": "string",
            "description": "string",
            "chapter_num": 5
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
            "meanings": [
                {
                    "part_of_speech": "n.",
                    "chinese_translation": "苹果",
                    "sort_order": 1
                }
            ]
        },
        ...
    ]
    """
    try:
        dictionary = Dictionary.objects.get(id=dict_id)
    except Dictionary.DoesNotExist:
        return Response({
            "error": "字典不存在"
        }, status=status.HTTP_404_NOT_FOUND)
    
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
    
    result = list(words_dict.values())
    serializer = DictWordDetailSerializer(result, many=True)
    
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_dictionary_chapter_words(request, dict_id):
    """
    获取指定字典各章节的单词详情（原 get_dictionary_island_words）
    
    需要 Bearer Token 认证
    
    路径参数:
    - dict_id: 字典ID
    
    响应示例:
    [
        {
            "chapter_inner_id": 1,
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
            "chapter_inner_id": 2,
            "words": [...]
        }
    ]
    
    说明:
    - 只返回 dict_chapter 表中已有的单词（已分配到章节的单词）
    - 如果某个章节还未分配单词，则不会出现在结果中
    """
    try:
        dictionary = Dictionary.objects.get(id=dict_id)
    except Dictionary.DoesNotExist:
        return Response({
            "error": "字典不存在"
        }, status=status.HTTP_404_NOT_FOUND)
    
    chapter_entries = DictChapter.objects.filter(
        dictionary_id=dict_id
    ).select_related(
        'dict_word_meaning__word',
        'dict_word_meaning__meaning'
    ).order_by('chapter_inner_id', 'dict_word_meaning__sort_order')
    
    # 按 chapter_inner_id 分组，再按 word 分组
    chapters_dict = {}
    for entry in chapter_entries:
        chapter_id = entry.chapter_inner_id
        dwm = entry.dict_word_meaning
        word_id = dwm.word.id
        word_text = dwm.word.words
        
        if chapter_id not in chapters_dict:
            chapters_dict[chapter_id] = {
                'chapter_inner_id': chapter_id,
                'words_dict': {}
            }
        
        if word_id not in chapters_dict[chapter_id]['words_dict']:
            chapters_dict[chapter_id]['words_dict'][word_id] = {
                'word': word_text,
                'meanings': []
            }
        
        chapters_dict[chapter_id]['words_dict'][word_id]['meanings'].append({
            'part_of_speech': dwm.meaning.part_of_speech,
            'chinese_translation': dwm.meaning.chinese_translation,
            'sort_order': dwm.sort_order
        })
    
    result = []
    for chapter_id in sorted(chapters_dict.keys()):
        chapter_data = chapters_dict[chapter_id]
        result.append({
            'chapter_inner_id': chapter_data['chapter_inner_id'],
            'words': list(chapter_data['words_dict'].values())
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
        "chapter_num": 5,
        "plans": [
            {
                "id": 1,
                "chapter_inner_id": 1,
                "is_activated": true,
                "is_locked": true,
                "learned_percentage": "0.00"
            },
            ...
        ]
    }
    
    说明:
    - 创建时会为该字典的每个章节创建一条学习计划记录
    - 只有 dict_chapter 表中已有的章节才会被创建
    - 激活时会激活该字典的所有章节计划，取消激活其他字典的计划
    """
    serializer = StudyPlanSelectSerializer(data=request.data)
    
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    user = request.user
    dict_id = serializer.validated_data['dict_id']
    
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
        
        plans_data = list(existing_plans.order_by('chapter_inner_id').values(
            'id', 'chapter_inner_id', 'is_activated', 'is_locked', 'learned_percentage'
        ))
        
        for p in plans_data:
            p['learned_percentage'] = str(p['learned_percentage'])
        
        return Response({
            "message": "学习计划已激活",
            "dict_id": dictionary.id,
            "dict_name": dictionary.dict_name,
            "chapter_num": dictionary.chapter_num,
            "plans": plans_data
        }, status=status.HTTP_200_OK)
    
    # 新建计划
    chapter_ids = DictChapter.objects.filter(
        dictionary_id=dict_id
    ).values_list('chapter_inner_id', flat=True).distinct().order_by('chapter_inner_id')
    
    if not chapter_ids:
        return Response({
            "error": "该字典尚未配置章节数据"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    # 取消激活其他字典的计划
    UserStudyPlan.objects.filter(user=user).update(is_activated=False)
    
    # 为每个章节创建学习计划记录
    chapter_ids_list = list(chapter_ids)
    first_chapter_id = min(chapter_ids_list) if chapter_ids_list else None
    
    study_plans = []
    for chapter_id in chapter_ids_list:
        study_plans.append(
            UserStudyPlan(
                user=user,
                dictionary=dictionary,
                chapter_inner_id=chapter_id,
                is_activated=True,
                is_locked=(chapter_id != first_chapter_id),
                learned_percentage=0.00
            )
        )
    
    created_plans = UserStudyPlan.objects.bulk_create(study_plans)
    
    # 创建 plan_id 映射 (chapter_inner_id -> plan)
    plan_map = {p.chapter_inner_id: p for p in created_plans}
    
    # 查询该字典在 dict_chapter 中的所有单词
    chapter_entries = DictChapter.objects.filter(
        dictionary_id=dict_id
    ).select_related('dict_word_meaning__word', 'dict_word_meaning__meaning')
    
    # 批量创建 user_ongoing_plan 记录
    ongoing_plans = []
    for entry in chapter_entries:
        dwm = entry.dict_word_meaning
        plan = plan_map.get(entry.chapter_inner_id)
        if plan:
            ongoing_plans.append(
                UserOngoingPlan(
                    user=user,
                    plan=plan,
                    dict_chapter=entry,
                    words=dwm.word.words,
                    part_of_speech=dwm.meaning.part_of_speech,
                    chinese_translation=dwm.meaning.chinese_translation,
                    learned_type='not_started',
                    is_frozen=False
                )
            )
    
    UserOngoingPlan.objects.bulk_create(ongoing_plans)
    
    # 构建响应
    plans_data = [{
        'id': p.id,
        'chapter_inner_id': p.chapter_inner_id,
        'is_activated': p.is_activated,
        'is_locked': p.is_locked,
        'learned_percentage': str(p.learned_percentage)
    } for p in created_plans]
    
    return Response({
        "message": "学习计划已创建并激活",
        "dict_id": dictionary.id,
        "dict_name": dictionary.dict_name,
        "chapter_num": dictionary.chapter_num,
        "plans": plans_data
    }, status=status.HTTP_200_OK)


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def delete_study_plan(request):
    """
    删除学习计划（删除该字典的所有章节计划）
    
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
    - 会删除该用户该字典的所有章节学习计划
    - 同时删除关联的 user_ongoing_plan 记录
    """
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
    
    study_plans = UserStudyPlan.objects.filter(user=user, dictionary_id=dict_id)
    
    if not study_plans.exists():
        return Response({
            "error": "学习计划不存在或无权访问"
        }, status=status.HTTP_404_NOT_FOUND)
    
    plan_ids = list(study_plans.values_list('id', flat=True))
    
    # 删除 user_ongoing_plan 中这些计划的所有单词记录
    UserOngoingPlan.objects.filter(plan_id__in=plan_ids).delete()
    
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
    查看学习计划进度（按章节分组）
    
    需要 Bearer Token 认证
    
    查询参数:
    - dict_id: 字典ID（必需）
    
    响应示例:
    {
        "dict_id": 1,
        "dict_name": "基础英语词汇",
        "chapter_num": 5,
        "chapters": [
            {
                "chapter_inner_id": 1,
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
                                "learned_type": "mastered",
                                "is_frozen": false
                            }
                        ]
                    }
                ]
            },
            {
                "chapter_inner_id": 2,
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
    
    try:
        dictionary = Dictionary.objects.get(id=dict_id)
    except Dictionary.DoesNotExist:
        return Response({
            "error": "字典不存在"
        }, status=status.HTTP_404_NOT_FOUND)
    
    study_plans = UserStudyPlan.objects.filter(
        user=user, 
        dictionary=dictionary
    ).order_by('chapter_inner_id')
    
    if not study_plans.exists():
        return Response({
            "error": "学习计划不存在，请先创建学习计划"
        }, status=status.HTTP_404_NOT_FOUND)
    
    plan_map = {p.id: p for p in study_plans}
    plan_ids = list(plan_map.keys())
    
    ongoing_plans = UserOngoingPlan.objects.filter(
        plan_id__in=plan_ids
    ).order_by('plan_id', 'words', 'part_of_speech')
    
    # 按 plan_id 分组，再按 word 分组
    chapters_data = {}
    for plan in study_plans:
        chapters_data[plan.id] = {
            'chapter_inner_id': plan.chapter_inner_id,
            'plan_id': plan.id,
            'is_activated': plan.is_activated,
            'is_locked': plan.is_locked,
            'learned_percentage': str(plan.learned_percentage),
            'words_dict': {}
        }
    
    for op in ongoing_plans:
        plan_id = op.plan_id
        word_text = op.words
        
        if plan_id not in chapters_data:
            continue
        
        if word_text not in chapters_data[plan_id]['words_dict']:
            chapters_data[plan_id]['words_dict'][word_text] = {
                'word': word_text,
                'meanings': []
            }
        
        chapters_data[plan_id]['words_dict'][word_text]['meanings'].append({
            'part_of_speech': op.part_of_speech,
            'chinese_translation': op.chinese_translation,
            'learned_type': op.learned_type,
            'is_frozen': op.is_frozen
        })
    
    # 转换为最终格式
    chapters_list = []
    for plan_id in [p.id for p in study_plans]:
        chapter_data = chapters_data[plan_id]
        chapters_list.append({
            'chapter_inner_id': chapter_data['chapter_inner_id'],
            'plan_id': chapter_data['plan_id'],
            'is_activated': chapter_data['is_activated'],
            'is_locked': chapter_data['is_locked'],
            'learned_percentage': chapter_data['learned_percentage'],
            'words': list(chapter_data['words_dict'].values())
        })
    
    return Response({
        "dict_id": dictionary.id,
        "dict_name": dictionary.dict_name,
        "chapter_num": dictionary.chapter_num,
        "chapters": chapters_list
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

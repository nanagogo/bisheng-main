#基础依赖导入
import asyncio #导入 Python 的异步操作工具箱。因为大模型和数据库查询很慢，为了不让网页卡死，后端必须用异步（Async）机制让代码“各忙各的”。
from typing import Optional #导入 Python 的类型提示工具箱。Optional[str] 就是说这个参数可以是字符串，也可以是 None（没有值）。这样代码更清晰，别人一看就知道这个参数不是必须的。

#引入 Bisheng 自己的业务模块（搬救兵）
from fastapi import APIRouter, Query #导入 FastAPI 的路由工具箱。APIRouter 就是用来定义一组相关的 API 接口的。Query 是用来定义查询参数的，比如 ?keyword=xxx&page=1 这种。
from fastapi.params import Depends #导入 FastAPI 的依赖注入工具箱。Depends 就是用来声明这个接口需要依赖某个东西，比如用户登录信息。FastAPI 会自动帮你处理这些依赖关系。

from bisheng.api.services.workflow import WorkFlowService#导入我们自己写的工作流服务。这个服务里面有个 get_all_flows 方法，可以帮我们获取所有在线的工作流和助手。
from bisheng.api.v1.schemas import resp_200#导入我们自己定义的响应格式。resp_200 就是一个函数，可以帮我们快速返回一个成功的响应，里面可以带上数据。
from bisheng.common.chat.manager import ChatManager#导入我们自己写的聊天管理器。这个管理器里面有一些方法，可以帮我们处理聊天相关的逻辑，比如获取用户的聊天记录，更新聊天状态等等。
from bisheng.common.dependencies.user_deps import UserPayload#导入我们自己定义的用户依赖。UserPayload 就是一个类，可以帮我们获取当前登录用户的信息，比如用户 ID、用户名、权限等等。通过 Depends(UserPayload.get_login_user)，我们就可以在接口里直接拿到当前用户的信息了。
from bisheng.database.models.flow import FlowStatus#导入我们自己定义的工作流状态枚举。FlowStatus.ONLINE.value 就是说我们只想获取在线的工作流和助手。
from bisheng.database.models.session import MessageSessionDao#导入我们自己定义的消息会话数据访问对象。MessageSessionDao 里面有一些方法，可以帮我们获取用户的聊天会话信息，比如用户和哪些助手有过聊天，最后一次聊天时间是什么时候等等。

#初始化大门与总管
router = APIRouter(tags=['Chat']) #创建一个新的路由对象，名字叫 router。这个 router 里面可以定义很多接口，这些接口都属于 Chat 这个标签。这样在文档里就会把它们归类在一起，方便查看。
chat_manager = ChatManager()#创建一个聊天管理器的实例。这个实例可以帮我们处理一些聊天相关的逻辑，比如获取用户的聊天记录，更新聊天状态等等。在这个接口里，我们暂时还没有用到它，但以后可能会用到，所以先创建好了。

#核心接口定义（服务员接单）
@router.get('/chat/online')#定义一个 GET 请求的接口，路径是 /chat/online。这个接口的作用是获取在线的工作流和助手。前端可以通过这个接口来展示用户可以使用的工作流和助手列表。http://IP:端口/api/v1/chat/online 且用的是 GET（拉取数据）方法时，就触发下面的函数。
async def get_online_chat(*,#这个接口的参数列表。因为我们有很多参数，所以用 * 来分隔一下，表示后面的参数都是关键字参数。
                          keyword: Optional[str] = None,#这个参数是用来搜索的。用户可以输入一个关键词，来搜索在线的工作流和助手。比如说用户输入“翻译”，那么就会返回所有名字里带有“翻译”的工作流和助手。
                          tag_id: Optional[int] = None,#这个参数是用来过滤的。用户可以选择一个标签，来过滤在线的工作流和助手。比如说用户选择了“办公”，那么就会返回所有带有“办公”标签的工作流和助手。
                          page: Optional[int] = 1,#这个参数是用来分页的。因为在线的工作流和助手可能很多，我们不想一次性返回给前端，导致页面卡死。所以我们用分页的方式，每次只返回一部分。page 就是表示当前是第几页，默认是第一页。
                          limit: Optional[int] = 10,#这个参数也是用来分页的。limit 就是表示每页返回多少条数据，默认是 10 条。比如说如果 page=2，limit=10，那么就会返回第 11 到第 20 条数据。
                          user: UserPayload = Depends(UserPayload.get_login_user)):#这个参数是用来获取当前用户信息的。通过 Depends(UserPayload.get_login_user)，我们就可以在接口里直接拿到当前用户的信息了。这样我们就可以根据用户的权限来返回不同的工作流和助手了。
    """Access to online workflows and assistants."""#这个字符串是接口的文档说明。当我们在浏览器里打开 API 文档的时候，这个说明就会显示在这个接口的描述里，告诉用户这个接口是用来干什么的。

    #业务逻辑开始：去数据库捞应用   #启动一个单独的后台线程去干脏活累活。
    data, total = await asyncio.to_thread(
        WorkFlowService.get_all_flows,#调用工作流服务的 get_all_flows 方法，来获取在线的工作流和助手列表。这个方法会返回一个列表和一个总数，列表里是符合条件的工作流和助手的信息，总数是符合条件的工作流和助手的总数量。因为这个方法可能会很慢，所以我们用 asyncio.to_thread 来把它放到一个线程里去执行，这样就不会阻塞主线程了。
        user, keyword, FlowStatus.ONLINE.value, tag_id, None, page, limit,#这些参数都是传给 get_all_flows 方法的。user 是当前用户信息，keyword 是搜索关键词，FlowStatus.ONLINE.value 是表示我们只想获取在线的工作流和助手，tag_id 是过滤标签，None 是排序方式（我们暂时不排序），page 和 limit 是分页参数。
        skip_pagination=True)

#核心逻辑：查询用户最近用过哪一个
    # Get user's last conversation time per app
    used_apps = await MessageSessionDao.get_user_used_apps(use_create_time=True)#调用消息会话数据访问对象的 get_user_used_apps 方法，来获取当前用户最近使用过的工作流和助手列表。这个方法会返回一个列表，列表里每个元素是一个元组，包含工作流或助手的 ID 和最后一次使用时间。use_create_time=True 表示我们要用创建时间来判断最后一次使用时间。
    used_map = {app[0]: app[1] for app in used_apps}#把最近使用过的工作流和助手列表转换成一个字典，方便后续查找。字典的 key 是工作流或助手的 ID，value 是最后一次使用时间。这样我们就可以快速判断某个工作流或助手是否被用户使用过，以及最后一次使用时间是什么时候。

    # Sort: apps with conversations first (by last used time DESC),
    #       then apps without (by update_time DESC)
#智能排序
    def sort_key(app):#这个函数是用来给工作流和助手列表排序的。我们希望用户最近使用过的工作流和助手排在前面，如果没有使用过的，就按更新时间排在后面。这个函数会返回一个元组，元组的第一个元素是 0 或 1，表示是否有聊天记录，第二个元素是最后一次使用时间或更新时间的负数，这样就可以实现降序排序。
        last_chat = used_map.get(app['id'])#从字典里获取当前工作流或助手的最后一次使用时间。如果没有使用过，就返回 None。
        if last_chat:#如果有最后一次使用时间，就返回 (0, -last_chat.timestamp())，表示这个工作流或助手有聊天记录，并且按最后一次使用时间降序排序。timestamp() 方法会把 datetime 对象转换成时间戳（秒数），负号表示降序。
            return (0, -last_chat.timestamp())
        return (1, -app['update_time'].timestamp() if app.get('update_time') else 0)

    data.sort(key=sort_key)#对工作流和助手列表进行排序。我们调用列表的 sort 方法，把 sort_key 函数作为排序的依据。这样就会把用户最近使用过的工作流和助手排在前面，如果没有使用过的，就按更新时间排在后面。

    # Manual pagination
    #手动切片分页与收尾送客
    total = len(data)#计算排序后的工作流和助手列表的总长度。因为我们之前用 skip_pagination=True 跳过了分页，所以现在我们需要手动计算总数。
    start_index = (page - 1) * limit#计算当前页的起始索引。比如说如果 page=2，limit=10，那么 start_index 就是 (2-1)*10=10，表示从第 11 条数据开始。
    end_index = start_index + limit#计算当前页的结束索引。比如说如果 page=2，limit=10，那么 end_index 就是 10+10=20，表示到第 20 条数据结束。
    data = data[start_index:end_index]#对工作流和助手列表进行切片，获取当前页的数据。比如说如果 page=2，limit=10，那么就会返回第 11 到第 20 条数据。

    return resp_200(data=data)#返回一个成功的响应，里面带上当前页的工作流和助手列表。resp_200 是我们自己定义的响应格式函数，它会帮我们把数据包装成一个标准的 JSON 格式，前端就可以直接使用了。

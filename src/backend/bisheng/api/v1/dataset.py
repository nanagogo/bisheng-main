from typing import List

from fastapi import APIRouter, Depends, Request

from bisheng.api.services.dataset_service import DatasetService
from bisheng.api.v1.schema.dataset_param import CreateDatasetParam
from bisheng.api.v1.schemas import UnifiedResponseModel, resp_200
from bisheng.common.dependencies.user_deps import UserPayload
from bisheng.database.models.dataset import DatasetRead

#门禁与总指挥
# build router
router = APIRouter(prefix='/dataset', tags=['FineTune'])#决定了只要是管理知识库的请求，网址开头必须是 /dataset。在自动生成的接口文档里，把它们归类到微调/数据管理标签下。

#接口一：获取知识库列表 —— 查
@router.get('/list', summary='Get dataset list')#这个接口的 URL 是 /dataset/list，访问这个接口的时候，URL 里必须带上 /list 的路径。这个接口的功能是获取数据集列表，支持分页和关键字搜索。keyword 参数是可选的字符串，用于搜索数据集名称或描述；page 参数是可选的整数，表示当前页码，默认为 1；limit 参数是可选的整数，表示每页显示的数据集数量，默认为 10。接口会根据 keyword、page 和 limit 来查询数据集，并返回符合条件的数据集列表和总数。
def list_dataset(*,
                 keyword: str = None,#keyword 参数是可选的字符串，用于搜索数据集名称或描述。如果提供了 keyword，接口会返回名称或描述中包含该关键字的数据集列表；如果没有提供 keyword，接口会返回所有数据集列表。
                 page: int = 1,#page 参数是可选的整数，表示当前页码，默认为 1。接口会根据 page 参数来计算查询数据集的起始位置，从而实现分页功能。
                 limit: int = 10) -> UnifiedResponseModel[List[DatasetRead]]:#limit 参数是可选的整数，表示每页显示的数据集数量，默认为 10。接口会根据 limit 参数来限制返回的数据集数量，从而实现分页功能。返回值是一个统一响应模型，包含数据集列表和总数。
    """
    Get dataset list 
    """
    res, count = DatasetService.build_dataset_list(page, limit, keyword)#调用 DatasetService.build_dataset_list 方法，传入 page、limit 和 keyword 参数，获取符合条件的数据集列表和总数。res 是数据集列表，count 是总数。
    return resp_200(data={'list': res, 'total': count})#返回统一响应模型，包含数据集列表和总数。

#接口二：创建全新知识库 —— 增
@router.post('/create', summary='Create Dataset')#这个接口的 URL 是 /dataset/create，访问这个接口的时候，URL 里必须带上 /create 的路径。这个接口的功能是创建一个新的数据集，需要传入数据集的相关信息。data 参数是一个 CreateDatasetParam 对象，包含数据集的名称、描述和其他必要信息。login_user 参数是当前登录用户的信息，通过 Depends(UserPayload.get_login_user) 获取。接口会根据 login_user 的权限来判断是否允许创建数据集，如果允许的话，就创建数据集，并返回创建成功的数据集信息，否则就返回相应的错误信息。
def create_dataset(
        *,
        request: Request,#request 参数是 FastAPI 提供的一个 Request 对象，表示 HTTP 请求对象，可以通过它获取请求的各种信息，比如请求头、请求体、查询参数等等。在这个接口里，我们通过 request 参数来获取当前请求的信息，以便在后续的逻辑中使用。
        data: CreateDatasetParam,#data 参数是一个 CreateDatasetParam 对象，包含数据集的名称、描述和其他必要信息。这个参数是通过请求体传递给接口的，FastAPI 会自动将请求体解析为 CreateDatasetParam 对象，并进行验证。
        login_user: UserPayload = Depends(UserPayload.get_login_user),#login_user 参数是当前登录用户的信息，通过 Depends(UserPayload.get_login_user) 获取。这个参数是通过 FastAPI 的依赖注入机制获取的，表示在调用这个接口之前，先执行 get_login_user 这个函数，获取当前登录用户的信息，并把它传递给 login_user 这个参数，以便在接口的实现逻辑中使用。
) -> UnifiedResponseModel:#返回值是一个统一响应模型，包含创建成功的数据集信息。
    """
    Create Dataset
    """
    dataset = DatasetService.create_dataset(login_user.user_id, data)#调用 DatasetService.create_dataset 方法，传入 login_user.user_id 和 data 参数，创建一个新的数据集。login_user.user_id 是当前登录用户的 ID，用于标识数据集的所有者；data 是 CreateDatasetParam 对象，包含数据集的名称、描述和其他必要信息。方法会根据 login_user 的权限来判断是否允许创建数据集，如果允许的话，就创建数据集，并返回创建成功的数据集信息，否则就返回相应的错误信息。
    return resp_200(data=dataset)#返回统一响应模型，包含创建成功的数据集信息。

#接口三：删除知识库 —— 删
@router.delete('/del', summary='Delete Dataset')#这个接口的 URL 是 /dataset/del，访问这个接口的时候，URL 里必须带上 /del 的路径。这个接口的功能是删除一个数据集，需要传入数据集的 ID。dataset_id 参数是一个整数，表示要删除的数据集的 ID。login_user 参数是当前登录用户的信息，通过 Depends(UserPayload.get_login_user) 获取。接口会根据 dataset_id 和 login_user 的权限来判断是否允许删除数据集，如果允许的话，就删除数据集，并返回 200 状态码，否则就返回相应的错误信息。
def delete_dataset(
        *,
        request: Request,#request 参数是 FastAPI 提供的一个 Request 对象，表示 HTTP 请求对象，可以通过它获取请求的各种信息，比如请求头、请求体、查询参数等等。在这个接口里，我们通过 request 参数来获取当前请求的信息，以便在后续的逻辑中使用。
        dataset_id: int,#dataset_id 参数是一个整数，表示要删除的数据集的 ID。这个参数是通过查询参数传递给接口的，FastAPI 会自动将查询参数解析为整数，并进行验证。
        login_user: UserPayload = Depends(UserPayload.get_login_user),#login_user 参数是当前登录用户的信息，通过 Depends(UserPayload.get_login_user) 获取。这个参数是通过 FastAPI 的依赖注入机制获取的，表示在调用这个接口之前，先执行 get_login_user 这个函数，获取当前登录用户的信息，并把它传递给 login_user 这个参数，以便在接口的实现逻辑中使用。
) -> UnifiedResponseModel:#返回值是一个统一响应模型，表示删除操作的结果。
    """
    Create Dataset
    """
    DatasetService.delete_dataset(dataset_id)#调用 DatasetService.delete_dataset 方法，传入 dataset_id 参数，删除指定的数据集。方法会根据 dataset_id 和 login_user 的权限来判断是否允许删除数据集，如果允许的话，就删除数据集，并返回 200 状态码，否则就返回相应的错误信息。
    return resp_200()#返回统一响应模型，表示删除操作成功。

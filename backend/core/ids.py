"""业务对象 ID 生成。

旧版知识点 ID 由大模型从 k1 开始编号，每次重新提取都会重排，
作答记录、错题和计划任务就失去了与知识点的关联。课设按计划书要求
改为「课程内持久 ID + 旧 ID 映射」：持久 ID 由这里生成，大模型返回的
k1/k2 只作为别名写入 kp_aliases 表。
"""

from __future__ import annotations

import secrets

PREFIX_COURSE = "crs"
PREFIX_MATERIAL = "mat"
PREFIX_KNOWLEDGE = "kp"
PREFIX_QUESTION = "q"
PREFIX_ANSWER = "ans"
PREFIX_TASK = "task"


def new_id(prefix: str) -> str:
    """生成形如 ``kp_3f9a1c77b2e4`` 的随机 ID。

    12 位十六进制在单机课程项目里碰撞概率可忽略；前缀让日志和接口
    调试时一眼能看出对象类型。
    """
    return f"{prefix}_{secrets.token_hex(6)}"

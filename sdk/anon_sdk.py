"""SDK 侧调用模拟：#2620 匿名 ID 与认证后会员身份关联（Python 模拟版）。

任务编码：S3-TRK-008。任务描述逐字要点：SDK 首次启动生成 anon_id
（UUID v4）并保存在本地；会员认证成功后 SDK 调用 setUser，之后的事件
由服务端按 token 填写 contact_id。

本文件是小程序 SDK 行为的 Python 模拟，供测试端到端跑通同一流程：
首次启动生成并持久化 anon_id、认证后调 setUser 产出 auth_success
事件、之后的上报事件只带 anon_id + token，不自带 contact_id
（contact_id 由服务端按 token 填写，见 src/identity_link.ingest_event）。

生产小程序侧的等价 TypeScript 调用见 sdk/setUser.example.ts。
本地存储用一个 JSON 文件模拟小程序本地存储；只存 anon_id 与 token，
不存任何真实个人信息。
"""

from __future__ import annotations

import json
import os
import uuid


class AnonSdk:
    """SDK 模拟：anon_id 生成与本地保存、setUser、上报事件。"""

    def __init__(self, storage_path: str) -> None:
        self.storage_path = storage_path
        self._state: dict = {}
        if os.path.exists(storage_path):
            with open(storage_path, encoding="utf-8") as f:
                self._state = json.load(f)
        self._anon_id: str | None = self._state.get("anon_id")
        self._token: str | None = self._state.get("token")

    def _save(self) -> None:
        with open(self.storage_path, "w", encoding="utf-8") as f:
            json.dump(self._state, f, ensure_ascii=False)

    def get_or_create_anon_id(self) -> str:
        """SDK 首次启动生成 anon_id（UUID v4）并保存在本地；已有则复用。"""
        if self._anon_id is None:
            self._anon_id = str(uuid.uuid4())
            self._state["anon_id"] = self._anon_id
            self._save()
        return self._anon_id

    def set_user(self, contact_id: str, token: str) -> dict:
        """会员认证成功后 SDK 调用 setUser：产出 auth_success 事件。

        返回的事件由服务端 handle_auth_success 处理；SDK 本身不写库。
        """
        anon_id = self.get_or_create_anon_id()
        self._token = token
        self._state["token"] = token
        self._save()
        return {
            "event_name": "auth_success",
            "anon_id": uuid.UUID(anon_id),
            "contact_id": uuid.UUID(contact_id),
            "source": "setUser",
            "token": token,
        }

    def track(self, event_name: str, payload: dict | None = None) -> dict:
        """上报一个事件：只带 anon_id + token，不自带 contact_id；
        contact_id 由服务端按 token 填写。"""
        return {
            "anon_id": uuid.UUID(self.get_or_create_anon_id()),
            "event_name": event_name,
            "token": self._token,
            "payload": payload or {},
        }

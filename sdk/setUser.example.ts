// SDK 侧调用示例（TypeScript，小程序端等价写法，仅作说明，不执行）。
//
// 任务编码：S3-TRK-008。任务描述逐字要点：SDK 首次启动生成 anon_id
// （UUID v4）并保存在本地；会员认证成功后 SDK 调用 setUser，之后的事件
// 由服务端按 token 填写 contact_id。
//
// Python 模拟版见 sdk/anon_sdk.py（测试跑的是那份模拟）。

import { v4 as uuidv4 } from 'uuid';

// 首次启动：生成 anon_id（UUID v4）并保存在本地
let anonId = wx.getStorageSync('anon_id') as string | undefined;
if (!anonId) {
  anonId = uuidv4();
  wx.setStorageSync('anon_id', anonId);
}

// 会员认证成功后调用 setUser：SDK 上报 auth_success 事件，服务端写关联
async function setUser(contactId: string, token: string): Promise<void> {
  await wx.request({
    url: `${TRACK_BASE}/events/auth_success`,
    method: 'POST',
    header: { Authorization: `Bearer ${token}` },
    data: { anon_id: anonId, contact_id: contactId, source: 'setUser' },
  });
}

// 之后的上报事件：只带 anon_id，不自带 contact_id；
// contact_id 由服务端按请求 token 填写。
async function track(eventName: string, token: string, payload: object): Promise<void> {
  await wx.request({
    url: `${TRACK_BASE}/events`,
    method: 'POST',
    header: { Authorization: `Bearer ${token}` },
    data: { anon_id: anonId, event_name: eventName, payload },
  });
}

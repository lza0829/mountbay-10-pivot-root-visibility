import React, { useEffect, useState } from "react";
import { get, post } from "../api.js";

export default function 传播台() {
  const [rows, setRows] = useState([]);
  const [解, set解] = useState({});
  const [err, setErr] = useState("");
  const load = async () => {
    try {
      const [账, h] = await Promise.all([get("/挂载账"), get("/核证")]);
      setRows(账.filter((r) => r.状态 === "已挂"));
      set解(Object.fromEntries(h.挂载.map((x) => [x.挂载号, x])));
    } catch (e) {
      setErr(String(e));
    }
  };
  useEffect(() => { load(); }, []);
  async function 设(挂载号, 传播) {
    try {
      await post(`/mnt/${挂载号}/prop`, { 传播 });
      await load();
    } catch (e) {
      setErr(String(e));
    }
  }
  function 解释格(r) {
    const x = 解[r.挂载号];
    if (!x) return <td className="静">…</td>;
    if (!x.valid) return <td className="bad">解释失败</td>;
    return <td className="path">{x.解释路径} @{x.坐标系世代}</td>;
  }
  return (
    <div className="牌">
      <h2>传播台</h2>
      <p>对已挂条目切换 private / shared / slave；解释列随根转移口径展示，便于核对传播与坐标系。</p>
      {err && <p className="bad">{err}</p>}
      <table className="表">
        <thead><tr><th>挂载号</th><th>目标</th><th>解释</th><th>当前传播</th><th>操作</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.挂载号}>
              <td className="path">{r.挂载号}</td>
              <td className="path">{r.目标路径}</td>
              {解释格(r)}
              <td>{r.传播}</td>
              <td className="行">
                {["private", "shared", "slave"].map((p) => (
                  <button key={p} onClick={() => 设(r.挂载号, p)}>{p}</button>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

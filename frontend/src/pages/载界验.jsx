import React, { useEffect, useState } from "react";
import { get } from "../api.js";

export default function 载界验() {
  const [v, setV] = useState(null);
  const [err, setErr] = useState("");
  const load = () => get("/载界验").then(setV).catch((e) => setErr(String(e)));
  useEffect(() => { load(); }, []);
  return (
    <div className="牌">
      <h2>载界验</h2>
      <p>核对名空间、挂载与忙点账是否自洽；并按挂载号展示解释路径与坐标系世代。</p>
      <div className="行"><button onClick={load}>重新核对</button></div>
      {err && <p className="bad">{err}</p>}
      {v && (
        <>
          <p className={v.valid ? "ok" : "bad"}>{v.valid ? "通过" : "未过"} · {v.说明}</p>
          <div className="格网">
            <div className="格"><span className="静">名空间</span><b>{v.名空间数}</b></div>
            <div className="格"><span className="静">已挂</span><b>{v.已挂数}</b></div>
            <div className="格"><span className="静">忙点</span><b>{v.忙点数}</b></div>
            <div className="格"><span className="静">世代单调</span><b>{v.世代单调 ? "是" : "否"}</b></div>
            <div className="格"><span className="静">物化互斥</span><b>{v.物化互斥 ? "是" : "否"}</b></div>
          </div>
          {v.issues && v.issues.length > 0 && (
            <ul>{v.issues.map((x, i) => <li key={i} className="bad">{x}</li>)}</ul>
          )}
          <h3>按挂载号的解释</h3>
          <table className="表">
            <thead><tr><th>挂载号</th><th>解释路径</th><th>坐标系世代</th><th>来源</th><th>valid</th></tr></thead>
            <tbody>
              {v.解释.map((x) => (
                <tr key={x.挂载号}>
                  <td className="path">{x.挂载号}</td>
                  <td className="path">{x.valid ? x.解释路径 : `失败：${x.原因}`}</td>
                  <td>{x.坐标系世代 ?? "—"}</td>
                  <td>{x.来源 || "—"}</td>
                  <td className={x.valid ? "ok" : "bad"}>{x.valid ? "是" : "否"}</td>
                </tr>
              ))}
              {v.解释.length === 0 && <tr><td colSpan="5" className="静">无已挂条目</td></tr>}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}

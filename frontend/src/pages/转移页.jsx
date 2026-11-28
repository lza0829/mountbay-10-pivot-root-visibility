import React, { useEffect, useState } from "react";
import { get, post } from "../api.js";

export default function 转移页() {
  const [根rows, set根rows] = useState([]);
  const [单, set单] = useState([]);
  const [sel, setSel] = useState("");
  const [新根, set新根] = useState("/newroot");
  const [注障, set注障] = useState(false);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    const g = await get("/名空间根");
    set根rows(g);
    set单(await get("/转移单"));
    setSel((s) => s || (g[0] ? g[0].名空间键 : ""));
  };
  useEffect(() => { load().catch((e) => setErr(String(e))); }, []);

  async function 转移() {
    setErr(""); setMsg("");
    try {
      const r = await post(`/ns/${sel}/pivot`, { 新根, 注入故障: 注障 });
      setMsg(`转移完成：${r.转移.旧根} → ${r.转移.新根}，世代 ${r.转移.旧世代} → ${r.转移.新世代}`);
    } catch (e) {
      setErr(String(e));
    }
    await load().catch(() => {});
  }

  const 当前 = 根rows.find((g) => g.名空间键 === sel);
  return (
    <div>
      <div className="牌">
        <h2>转移页</h2>
        <p>根转移与已挂解释重写/钉快照同票；转移中新挂与读解释失败闭；半截转移回滚到转移前水位。臂在入册时选定，互斥物化。</p>
        <div className="行">
          <select value={sel} onChange={(e) => setSel(e.target.value)}>
            {根rows.map((g) => (
              <option key={g.名空间键} value={g.名空间键}>{g.别名 || g.名空间键}（{g.臂}）</option>
            ))}
          </select>
          <input value={新根} onChange={(e) => set新根(e.target.value)} placeholder="/newroot" />
          <label className="静"><input type="checkbox" checked={注障} onChange={(e) => set注障(e.target.checked)} /> 注入半截故障</label>
          <button className="主钮" disabled={!sel} onClick={转移}>根转移</button>
        </div>
        {当前 && (
          <p className="静">当前根 <span className="path">{当前.根路径}</span> · 世代 <b>{当前.世代}</b> · 臂 {当前.臂}{当前.转移中 ? " · 转移中" : ""}</p>
        )}
        {msg && <p className="ok">{msg}</p>}
        {err && <p className="bad">{err}</p>}
      </div>
      <div className="牌">
        <h2>名空间根</h2>
        <table className="表">
          <thead><tr><th>键</th><th>臂</th><th>当前根</th><th>世代</th><th>转移中</th></tr></thead>
          <tbody>
            {根rows.map((g) => (
              <tr key={g.名空间键}>
                <td className="path">{g.名空间键}</td>
                <td>{g.臂}</td>
                <td className="path">{g.根路径}</td>
                <td>{g.世代}</td>
                <td>{g.转移中 ? "是" : "否"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="牌">
        <h2>转移单</h2>
        <p>每笔记转移前后根与世代；回滚单的新世代必须等于旧世代（水位不变）。</p>
        <table className="表">
          <thead><tr><th>转移号</th><th>臂</th><th>旧根</th><th>新根</th><th>世代</th><th>状态</th><th>发起时</th></tr></thead>
          <tbody>
            {单.map((r) => (
              <tr key={r.转移号}>
                <td className="path">{r.转移号}</td>
                <td>{r.臂}</td>
                <td className="path">{r.旧根}</td>
                <td className="path">{r.新根}</td>
                <td>{r.旧世代} → {r.新世代}</td>
                <td className={r.状态 === "完成" ? "ok" : "bad"}>{r.状态}</td>
                <td className="静">{r.发起时}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

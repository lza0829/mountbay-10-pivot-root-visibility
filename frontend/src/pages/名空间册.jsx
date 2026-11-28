import React, { useEffect, useState } from "react";
import { get, post } from "../api.js";

export default function 名空间册() {
  const [rows, setRows] = useState([]);
  const [根map, set根map] = useState({});
  const [err, setErr] = useState("");
  const load = async () => {
    const [册, 根] = await Promise.all([get("/名空间册"), get("/名空间根")]);
    setRows(册);
    set根map(Object.fromEntries(根.map((g) => [g.名空间键, g])));
  };
  useEffect(() => { load().catch((e) => setErr(String(e))); }, []);
  function 入册(臂) {
    post("/演示/入册", { 别名: `演示名空间·${臂 === "snap" ? "快照臂" : "映射臂"}`, 臂 })
      .then(load)
      .catch((e) => setErr(String(e)));
  }
  return (
    <div className="牌">
      <h2>名空间册</h2>
      <p>登记可挂载的名空间边界；入册时选定解释臂（快照臂 snap / 映射臂 map），互斥物化，选定不改。</p>
      <div className="行">
        <button className="主钮" onClick={() => 入册("snap")}>登记·快照臂</button>
        <button onClick={() => 入册("map")}>登记·映射臂</button>
      </div>
      {err && <p className="bad">{err}</p>}
      <table className="表">
        <thead><tr><th>键</th><th>别名</th><th>类型</th><th>臂</th><th>当前根</th><th>世代</th><th>入册时</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.名空间键}>
              <td className="path">{r.名空间键}</td>
              <td>{r.别名}</td>
              <td>{r.类型}</td>
              <td>{根map[r.名空间键]?.臂 ?? "snap"}</td>
              <td className="path">{根map[r.名空间键]?.根路径 ?? "/"}</td>
              <td>{根map[r.名空间键]?.世代 ?? 0}</td>
              <td className="静">{r.入册时}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

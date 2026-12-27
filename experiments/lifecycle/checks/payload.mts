/** Offline replay through the real stdio client mapper and tool formatter. */
import * as fs from "node:fs"
import * as path from "node:path"
const here = import.meta.dirname
const root = process.env.LAB_ROOT || path.resolve(here, "../base")
const { AutoMemClient } = await import(root+"/mcp-automem/src/automem-client.ts")
const { buildRecallMemoryResponse } = await import(root+"/mcp-automem/src/recall-memory.ts")
const size = (obj) => Buffer.byteLength(JSON.stringify(obj))
const out = {}
delete process.env.AUTOMEM_RECALL_TOKEN_BUDGET
for (const name of ["diamond","long","fetch"]) {
  const raw=JSON.parse(fs.readFileSync(path.join(here,"raw_"+name+".json"),"utf8"))
  const client=new AutoMemClient({endpoint:"http://127.0.0.1:0"})
  client.makeRequest=async()=>raw
  const phrase=name==="diamond"?"Insure the vehicle before departure.":"Daily context briefing."
  const occurrences=(o)=>JSON.stringify(o).split(phrase).length-1
  const row=out[name]={api_bytes:size(raw),api_repetitions:occurrences(raw)}
  for(const format of ["text","items","detailed","json"]) {
    const args=name==="fetch"?{memory_id:raw.memory.id,format}:{query:raw.query,format}
    const result=await buildRecallMemoryResponse(client,args)
    const t=result.content.map(c=>c.text).join("\n")
    const s=result.structuredContent
    const a=JSON.parse(JSON.stringify(result))
    for (const block of a.content) block.text=block.text.replace(/ \[daily-context, long-fixture, [^\]]+\]/g,"")
    for (const item of a.structuredContent.results) delete item.tags
    row[format]={results:s.results.length,text_bytes:Buffer.byteLength(t),structured_bytes:size(s),total_bytes:size(result),phrase_copies_text:occurrences(t),phrase_copies_structured:occurrences(s),tags_in_text:t.includes("sample-45"),shows_causal_label_in_text:t.includes("LEADS_TO"),shows_causal_label_in_structured:JSON.stringify(s).includes("LEADS_TO"),first_content_chars:s.results[0].content.length}
    if (format==="text" && name==="long") row[format].delta_removing_only_tags=size(result)-size(a)
  }
}
fs.writeFileSync(path.join(here,"payload.json"),JSON.stringify(out,null,2))
for(const [k,v] of Object.entries(out))console.log(k,v.api_bytes,v.api_repetitions,v.text, v.detailed.total_bytes,v.json.total_bytes)

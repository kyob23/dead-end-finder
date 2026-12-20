#!/usr/bin/env node
// Dead End Finder connector for Claude: an MCP server over stdio, no packages needed.
// Tools: search_dead_ends, drug_profile, check_list, get_record.
// Data: DEAD_ENDS_DATA (a dead-ends.json or .json.gz), else ./data/dead-ends-lite.json.gz
"use strict";
const fs = require("fs"), path = require("path"), zlib = require("zlib"), readline = require("readline");

const FILE = process.env.DEAD_ENDS_DATA || path.join(__dirname, "data", "dead-ends-lite.json.gz");
const raw = fs.readFileSync(FILE);
const DATA = JSON.parse((FILE.endsWith(".gz") ? zlib.gunzipSync(raw) : raw).toString("utf8"));
const T = DATA.trials, D = DATA.drugs;
const nm = s => String(s ?? "").toLowerCase().replace(/\s+/g, " ").trim();
const DN = D.map(g => g.map(nm));
const by = D.map(() => []);
T.forEach(t => { t.d = t.d || []; t.c = t.c || []; t.k = t.k || []; t.ph = t.ph || []; t.txt = nm([t.t, t.c.join(" "), t.k.join(" "), t.d.map(g => D[g].join(" ")).join(" ")].join(" ")); t.d.forEach(g => by[g].push(t)); });

const TG = (DATA.targets || []).map(t => t[0]), TGKIND = Object.fromEntries((DATA.targets || []).map(t => t));
const byTG = TG.map(() => []);
T.forEach(t => (t.tg || []).forEach(i => { if (byTG[i]) byTG[i].push(t); }));

const REASONS = { efficacy: "Didn't work", safety: "Safety problems", enrollment: "Couldn't enroll", business: "Business or funding", supply: "Drug supply", logistics: "Site or staff", other: "Other reason", unknown: "No reason given" };
const RANK = Object.fromEntries(Object.keys(REASONS).map((k, i) => [k, i]));
const NOT_FAILED = new Set(["enrollment", "business", "supply", "logistics"]);
const terms = q => String(q).split(/\s*(?:\+|,|&|\bvs\.?\b|\bversus\b|\band\b|\bwith\b|\bplus\b)\s*/i).map(nm).filter(s => s.length >= 2);
const starts = (n, t) => n.startsWith(t) || n.includes(" " + t) || n.includes("-" + t) || n.includes("(" + t);
const groupsFor = t => DN.flatMap((g, i) => g.some(n => n === t || (t.length >= 3 && starts(n, t))) ? [i] : []);
const reEsc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const url = t => t.s === "p" ? `https://pubmed.ncbi.nlm.nih.gov/${t.id}/` : t.s === "r" ? "" : `https://clinicaltrials.gov/study/${t.id}`;
const order = rs => [...rs].sort((a, b) => (RANK[a.r] ?? 9) - (RANK[b.r] ?? 9) || (+b.yr || 0) - (+a.yr || 0));
const row = t => ({ id: t.id, type: t.s === "p" ? "paper" : t.s === "r" ? "lab report" : t.s === "c" ? "completed trial, missed primary endpoint (computed from its posted p-values, not stated by the sponsor)" : "trial (" + nm(t.st) + ")", reason: REASONS[t.r] || t.r, year: t.yr || null, title: t.t, why: t.why || null, phase: t.ph.join(", ") || null, drugs: t.d.map(g => D[g][0]).slice(0, 6), url: url(t), has_results: !!t.res });
function summary(rs) { const c = {}; rs.forEach(t => c[REASONS[t.r]] = (c[REASONS[t.r]] || 0) + 1); return { records: rs.length, stopped_trials: rs.filter(t => t.s === "t").length, completed_missed_endpoint: rs.filter(t => t.s === "c").length, papers: rs.filter(t => t.s === "p").length, by_reason: c }; }
function matchDrug(term) {
 const t = nm(term); let best = -1;
 DN.forEach((g, i) => { if (by[i].length && g.includes(t) && (best < 0 || by[i].length > by[best].length)) best = i; });
 if (best < 0 && t.length >= 4) groupsFor(t).forEach(i => { if (by[i].length && (best < 0 || by[i].length > by[best].length)) best = i; });
 return best;
}
const lim = (n, d) => Math.max(1, Math.min(100, +n || d));

const NOTHING_FOUND = "No FAILURE on record. This archive holds only stopped trials and negative papers, so it cannot say whether this has been tried: trials that finished, and trials still running, are not in it. Tell the person that plainly and point them to ClinicalTrials.gov and PubMed; never treat an empty result as a reason to go ahead.";

const TOOLS = [
 { name: "search_dead_ends", description: "Search stopped cancer trials and negative-result papers. Terms joined by +, 'and', 'with' or commas must all match (drug names with all their aliases, genes, cancer types, words). Returns counts by reason and the matching records with quoted reasons and links.",
   inputSchema: { type: "object", properties: { query: { type: "string", description: "e.g. 'sotorasib + cetuximab', 'KRAS colorectal', 'MK-3475'" }, limit: { type: "integer", description: "records to return (default 20, max 100)" } }, required: ["query"] },
   run({ query, limit }) {
    const info = terms(query).map(term => ({ term, g: new Set(groupsFor(term)), re: new RegExp("(^|[^a-z0-9])" + reEsc(term), "i") }));
    const hits = info.length ? T.filter(t => info.every(x => t.d.some(d => x.g.has(d)) || x.re.test(t.txt))) : [];
    return { query, note: hits.length ? undefined : NOTHING_FOUND, matched_names: Object.fromEntries(info.map(x => [x.term, [...new Set([...x.g].flatMap(g => D[g]))].slice(0, 12)])), summary: summary(hits), records: order(hits).slice(0, lim(limit, 20)).map(row) };
   } },
 { name: "drug_profile", description: "Everything on record for one drug, found by any of its names (generic, brand, lab code): counts by reason, how many trials stopped for reasons unrelated to whether it worked, cancers it was tested in, common partners and the records.",
   inputSchema: { type: "object", properties: { name: { type: "string" }, limit: { type: "integer" } }, required: ["name"] },
   run({ name, limit }) {
    const g = matchDrug(name);
    if (g < 0) return { query: name, found: false, note: NOTHING_FOUND,
      clinicaltrials: "https://clinicaltrials.gov/search?cond=cancer&intr=" + encodeURIComponent(name),
      pubmed: "https://pubmed.ncbi.nlm.nih.gov/?term=" + encodeURIComponent(`"${name}" AND cancer`) };
    const rs = order(by[g]), conds = {}, partners = {};
    rs.forEach(t => { new Set(t.c).forEach(c => conds[c] = (conds[c] || 0) + 1); t.d.forEach(x => { if (x !== g) partners[D[x][0]] = (partners[D[x][0]] || 0) + 1; }); });
    const top = o => Object.entries(o).sort((a, b) => b[1] - a[1]).slice(0, 8);
    return { drug: D[g][0], other_names: D[g].slice(1, 40), summary: summary(rs), stopped_not_failed: rs.filter(t => t.s === "t" && NOT_FAILED.has(t.r)).length, top_conditions: top(conds), often_paired_with: top(partners), records: rs.slice(0, lim(limit, 20)).map(row) };
   } },
 { name: "check_list", description: "Check a list of candidate drugs (from a screen, model or paper) against the archive. Each gets a verdict: failed before, stopped but not failed, stopped for an unclear reason, or no record.",
   inputSchema: { type: "object", properties: { names: { type: "array", items: { type: "string" }, description: "candidate drug names, up to 300" } }, required: ["names"] },
   run({ names }) {
    const seen = new Set();
    return (names || []).map(n => String(n).replace(/^\s*\d+[.)]\s*/, "").trim()).filter(n => n && !seen.has(nm(n)) && seen.add(nm(n))).slice(0, 300).map(n => {
     const g = matchDrug(n); if (g < 0) return { candidate: n, verdict: "no failure on record", note: "not the same as untested" };
     const rs = by[g], fail = rs.filter(t => t.r === "efficacy" || t.r === "safety").length, unf = rs.filter(t => t.s === "t" && NOT_FAILED.has(t.r)).length;
     return { candidate: n, verdict: fail ? "failed before" : unf ? "stopped, not failed" : "stopped, reason unclear", matched: D[g][0], didnt_work_or_unsafe: fail, stopped_not_failed: unf, all_dead_ends: rs.length };
    });
   } },
 { name: "target_profile", description: "Everything on record against one drug target (KRAS, EGFR, PD-1, BCMA and about 80 others): which drugs were tried against it, in which cancers, and what happened. Trials have no target field, so these are found by pattern in each record's title, keywords, conditions and drug names - say so when citing them.",
   inputSchema: { type: "object", properties: { name: { type: "string", description: "a target or gene, e.g. 'KRAS'" }, limit: { type: "integer" } }, required: ["name"] },
   run({ name, limit }) {
    const want = nm(name);
    let i = TG.findIndex(t => nm(t) === want);
    if (i < 0) i = TG.findIndex(t => nm(t).includes(want));
    if (i < 0) return { query: name, found: false, known_targets: TG.slice(0, 40), note: "No target of that name in the archive." };
    const rs = order(byTG[i]), drugs = {}, conds = {};
    rs.forEach(t => { t.d.forEach(g => drugs[D[g][0]] = (drugs[D[g][0]] || 0) + 1);
                      new Set(t.c).forEach(c => conds[c] = (conds[c] || 0) + 1); });
    const top = o => Object.entries(o).sort((a, b) => b[1] - a[1]).slice(0, 10);
    return { target: TG[i], kind: TGKIND[TG[i]], summary: summary(rs), drugs_most_often_tried: top(drugs),
             top_conditions: top(conds), records: rs.slice(0, lim(limit, 20)).map(row),
             caveat: "found by pattern, not a curated field: read the records" };
   } },
 { name: "get_record", description: "One trial or paper in full by its NCT id or PMID, including posted results (primary outcomes, statistics, serious adverse events, limitations) when the sponsor posted them.",
   inputSchema: { type: "object", properties: { id: { type: "string" } }, required: ["id"] },
   run({ id }) { const t = T.find(t => nm(t.id) === nm(id)); return t ? { ...row(t), conditions: t.c, sponsor: t.sp || null, enrolled: t.n ?? null, results: t.res || null } : { id, found: false }; } }
];

const send = m => process.stdout.write(JSON.stringify(m) + "\n");
readline.createInterface({ input: process.stdin }).on("line", line => {
 let m; try { m = JSON.parse(line); } catch (e) { return send({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } }); }
 const { id, method, params } = m;
 if (id === undefined) return; // notifications need no answer
 if (method === "initialize") return send({ jsonrpc: "2.0", id, result: { protocolVersion: (params && params.protocolVersion) || "2025-06-18", capabilities: { tools: {} }, serverInfo: { name: "dead-end-finder", version: "0.2.0" }, instructions: `Archive of stopped cancer trials and negative-result papers, built ${DATA.built}. Check ideas here before recommending them; quote reasons and give links. Reasons were sorted by keywords and can be wrong. It holds FAILURES ONLY: an empty result means no failure is on record, never that something is untested or safe to pursue.` } });
 if (method === "ping") return send({ jsonrpc: "2.0", id, result: {} });
 if (method === "tools/list") return send({ jsonrpc: "2.0", id, result: { tools: TOOLS.map(({ run, ...t }) => t) } });
 if (method === "tools/call") {
  const tool = TOOLS.find(t => t.name === (params && params.name));
  if (!tool) return send({ jsonrpc: "2.0", id, error: { code: -32602, message: "Unknown tool" } });
  try { return send({ jsonrpc: "2.0", id, result: { content: [{ type: "text", text: JSON.stringify(tool.run(params.arguments || {}), null, 1) }] } }); }
  catch (e) { return send({ jsonrpc: "2.0", id, result: { isError: true, content: [{ type: "text", text: String(e && e.message || e) }] } }); }
 }
 send({ jsonrpc: "2.0", id, error: { code: -32601, message: "Method not found" } });
});

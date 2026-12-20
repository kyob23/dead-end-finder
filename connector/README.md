# Dead End Finder connector for Claude

Lets Claude search the archive in any chat: stopped cancer trials, negative-result papers, posted trial results and every known name for each drug.

Tools Claude gets:

| Tool | What it does |
|---|---|
| `search_dead_ends` | Records matching every term: drugs (with all their names), genes, cancers, words |
| `drug_profile` | One drug: counts by reason, other names, cancers, partners, records |
| `target_profile` | One target (KRAS, EGFR, PD-1…): drugs tried against it, cancers, records |
| `check_list` | A verdict for each candidate in a list |
| `get_record` | One trial or paper in full, with posted results |

It needs nothing but Node.js 18 or newer (free from nodejs.org). No packages to install.

## Add it to Claude Desktop (your own computer)

1. Unzip the project somewhere that will stay put, for example `C:\Users\kyleo\Documents\dead-end-finder`.
2. In Claude Desktop, open **Settings → Developer → Edit Config**. That opens `claude_desktop_config.json`.
3. Add this (merge it with anything already there), with your real path:

```json
{
  "mcpServers": {
    "dead-end-finder": {
      "command": "node",
      "args": ["C:\\Users\\kyleo\\Documents\\dead-end-finder\\connector\\server.js"]
    }
  }
}
```

4. Quit Claude Desktop fully and reopen it. Ask: "Has pembrolizumab with lenvatinib hit any dead ends?"

## Keeping the data fresh

The connector reads `data/dead-ends-lite.json.gz`. After you rebuild the archive, run

```bash
python3 export_lite.py site/dead-ends.json
```

from the project folder, then restart Claude Desktop. To point it at another file, set `DEAD_ENDS_DATA` in the config's `"env"`.

## Sharing it with other researchers

This version runs on each person's own computer. A connector anyone can add by URL (a "remote" connector) needs the same tools served over HTTPS from a small server. That's the next step, not built yet. Lab reports logged on the web page aren't in this offline copy.

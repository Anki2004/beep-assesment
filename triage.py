#!/usr/bin/env python3
"""Pehla Kadam support triage: tags each message with one of 8 intents.
Usage: python3 triage.py support_messages_200.csv out.csv [--llm] [--drafts drafts.csv]
Output: out.csv with columns message_id,intent,draft_reply. draft_reply is filled only for the
message_ids listed in drafts.csv (the 10 hand-written replies); all other rows are left blank.
Pass 1: deterministic rules (free, instant). Pass 2 (only for messages no rule matches,
or all of them with --llm): Claude via the Anthropic API using tagging_prompt.txt.
Needs ANTHROPIC_API_KEY and `pip install anthropic` only if the LLM pass runs."""
import csv, json, re, sys, os
INTENTS = ["payment_failed","refund_request","certificate_not_received","login_issue",
           "course_access","price_question","job_guarantee_question","stop_messages"]
# Order matters: first match wins.
RULES = [
 ("stop_messages", r"\bstop\b|unsubscribe|remove my number|mat bhejo"),
 ("job_guarantee_question", r"placement|\bjobs?\b|job milegi|internship|compan(y|ies)"),
 ("refund_request", r"refund|cancel my order|return my money"),
 ("certificate_not_received", r"certificate"),
 ("payment_failed", r"paisa kat|amount (gone|deducted)|debited|transaction failed|payment failed|payment pending|money deducted"),
 ("login_issue", r"\botp\b|login|log in|password|user not found|logout"),
 ("price_question", r"price|discount|\bemi\b|mehenga|expensive|\bcost\b|fees?\b"),
 ("course_access", r"locked|khul nahi|purchased course|not loading|audio missing|video|module|lesson|access"),
]
def rule_tag(msg):
    m = msg.lower()
    for intent, pat in RULES:
        if re.search(pat, m): return intent
    return None
def llm_tag(batch, model="claude-haiku-5-5", size=25):
    import anthropic
    client = anthropic.Anthropic()
    system = open(os.path.join(os.path.dirname(__file__), "tagging_prompt.txt")).read()
    out = {}
    for i in range(0, len(batch), size):
        chunk = batch[i:i+size]
        payload = json.dumps([{"message_id": r["message_id"], "message": r["message"]} for r in chunk], ensure_ascii=False)
        for attempt in range(3):
            resp = client.messages.create(model=model, max_tokens=1500,
                system=[{"type":"text","text":system,"cache_control":{"type":"ephemeral"}}],
                messages=[{"role":"user","content":payload}])
            txt = resp.content[0].text
            try:
                arr = json.loads(txt[txt.index("["):txt.rindex("]")+1])
                got = {a["message_id"]: a["intent"] for a in arr}
                if all(got.get(r["message_id"]) in INTENTS for r in chunk):
                    out.update(got); break
            except Exception: pass
        else:
            raise RuntimeError(f"LLM output invalid for batch starting {chunk[0]['message_id']}")
    return out
def load_drafts(path):
    if not path or not os.path.exists(path): return {}
    return {r["message_id"]: r["draft_reply"] for r in csv.DictReader(open(path, encoding="utf-8"))}
def main(inp, outp, use_llm_all=False, drafts_path=None):
    drafts = load_drafts(drafts_path)
    rows = list(csv.DictReader(open(inp, encoding="utf-8")))
    tags = {} if use_llm_all else {r["message_id"]: rule_tag(r["message"]) for r in rows}
    todo = [r for r in rows if not tags.get(r["message_id"])]
    if todo: tags.update(llm_tag(todo))
    with open(outp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["message_id","intent","draft_reply"])
        for r in rows: w.writerow([r["message_id"], tags[r["message_id"]], drafts.get(r["message_id"], "")])
    print(f"tagged {len(rows)} messages; {len(todo)} went to the LLM; {sum(1 for r in rows if r['message_id'] in drafts)} drafts attached")
if __name__ == "__main__":
    dp = sys.argv[sys.argv.index("--drafts")+1] if "--drafts" in sys.argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), "drafts.csv")
    main(sys.argv[1], sys.argv[2], "--llm" in sys.argv, dp)
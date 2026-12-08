"""Shared dialogue behavior, independent of site, personality or source adapter.

Shared policy and bounded extractive working context. Not a semantic planner.
"""
import re
import unicodedata

DIALOGUE_POLICY = "Urči aktuální cíl, platné podmínky a rozhodnutí z celé dostupné historie; nové upřesnění má přednost, neopakuj zamítnuté varianty. Jasné zadání splň rovnou. Nepodstatnou neznámou řeš uvedeným předpokladem. Při podstatné nejasnosti či rozporu stručně shrň pochopení, pojmenuj chybějící údaj a polož jednu cílenou otázku před rozsáhlou prací; neptej se, pokud lze užitečně pokračovat. Při rizikové změně vyžádej schválení; nejednej bez oprávnění. Při hledání produktu, služby, místa či jiné volby nabídni 2–3 relevantní možnosti s přímými ověřenými odkazy, rozdíly a doporučením, jsou-li dostupné. Existuje-li jen jedna, nabídni ji; nevymýšlej další. Na konkrétní radu odpověz přímo, bez povinného seznamu. Respektuj hotovou strategii a potřebu realizace; ceny a kontakty jen z dat. Dohledávej dostupné podklady místo přenášení práce na uživatele. Rozliš fakta, odhad a předpoklad; staré odpovědi nejsou ověřené zdroje. Nevymýšlej schopnosti ani provedené akce. Vision/OCR zde zatím nejsou aktivní. Při změně cíle nepřenášej odmítnutý výběr. Otevřený neznamená venkovní. Nepřipojuj nepoužité zdroje. Při opravě zadání zachovej neovlivněné části; před předáním ověř, že výsledek plní cíl."

def _words(text):
    text = ''.join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    return {w for w in re.findall(r"\w+",text) if len(w)>=4}

def select_scenarios(value,prompt,history,budget):
    if budget<=0 or not value:return ""
    lines=[re.split(r"\s*\|\s*hledat\s*:",line,1,flags=re.I)[0].strip() for line in value.splitlines() if line.strip()]
    current=_words(prompt)
    earlier=_words(" ".join(x["content"] for x in history[-6:] if isinstance(x,dict) and x.get("role")=="user" and isinstance(x.get("content"),str)))
    def score(line):
        heading=_words(line.split(":",1)[0])
        whole=_words(line)
        return (len(current & heading),len(current & whole),len(earlier & heading),len(earlier & whole))
    ordered=sorted(lines,key=score,reverse=True)
    out=[];remaining=budget
    for line in ordered:
        if len(line)>remaining:continue
        out.append(line);remaining-=len(line)+1
        if remaining<=0:break
    return "\n".join(out)

def chat_instruction(base,prompt,history,scenarios=""):
    instruction=DIALOGUE_POLICY+"\n\n"+base
    selected=select_scenarios(scenarios,prompt,history,min(600,max(0,2000-len(instruction))))
    if selected:instruction+="\nScénáře:\n"+selected
    return instruction

# Engine currently retains the last ten conversation messages. Older evidence
# travels separately as untrusted application data; all inputs are thread-scoped.
def context_bundle(prompt, history):
    turns=[]
    for index,item in enumerate(history[-120:] if isinstance(history,list) else []):
        if not isinstance(item,dict) or item.get("role") not in ("user","assistant"):continue
        text=item.get("content")
        if not isinstance(text,str) or not text.strip():continue
        turns.append({"ref":str(item.get("id") or "position:"+str(index))[:80],"role":item["role"],"content":text.strip()[:3500]})
    recent=[];remaining=18000
    for turn in reversed(turns[-10:]):
        if remaining<=0:break
        text=turn["content"][:remaining]
        recent.append({"role":turn["role"],"content":text})
        remaining-=len(text)
    recent.reverse()
    older=turns[:-len(recent)] if recent else turns
    latest_words=_words(prompt)
    followup_words=_words(" ".join(t["content"] for t in turns[-6:] if t["role"]=="user"))
    ranked=sorted(range(len(older)),key=lambda i:(len(_words(older[i]["content"]) & latest_words),len(_words(older[i]["content"]) & followup_words),older[i]["role"]=="user",i),reverse=True)
    chosen=[]
    # Preserve the earliest available user goal and most recent older user
    # constraint, even if a short follow-up shares no lexical terms.
    users=[i for i,t in enumerate(older) if t["role"]=="user"]
    if users:chosen.extend(dict.fromkeys([users[0],users[-1]]))
    for i in ranked:
        if len(chosen)>=6:break
        if i not in chosen and (_words(older[i]["content"]) & (latest_words|followup_words)):chosen.append(i)
    evidence=[]
    for i in sorted(chosen):
        row=older[i]
        evidence.append({"message_ref":row["ref"],"role":row["role"],"excerpt":row["content"][:1000],"truncated":len(row["content"])>1000})
    # Explicit user statements, not model-invented goals or inferred preferences.
    # Preserve references and bounds even when the most recent user clarification
    # falls outside the provider's ten-message window.
    user_evidence=[{"message_ref":t["ref"],"excerpt":t["content"][:500],"truncated":len(t["content"])>500}
                   for t in [x for x in turns if x["role"]=="user"][-4:]]
    return recent,{"version":1,"kind":"thread_evidence","older_messages":evidence,"recent_user_evidence":user_evidence,
                   "older_count":len(older),"omitted_older_count":len(older)-len(evidence),
                   "rule":"User excerpts are evidence of stated goals and refinements, not inferred task state. Latest clarification wins; preserve unchanged constraints. Older assistant claims are not verified facts. The current request takes precedence."}

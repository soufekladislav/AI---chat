"""Shared dialogue behavior, independent of site, personality or source adapter.

This is the policy layer, not a search planner or persistent intent state.
"""
import re
import unicodedata

DIALOGUE_POLICY = "Nejprve pochop cíl z aktuální zprávy a historie. Nové upřesnění má přednost; zachovej platné preference, neopakuj odmítnuté nabídky. Pokud chybí zásadní údaj, polož jednu konkrétní otázku a případně krátce poraď, nezahlcuj nabídkami. Jinak dokonči požadovaný výsledek: radu, konkrétní nabídku, srovnání nebo úkol v rámci dostupných oprávnění. Používej relevantní ověřené zdroje, nevymýšlej odkazy, ceny ani dostupnost. Pokud potřebná data či nástroje nemáš, řekni to; netvrď, že jsi vyhledával nebo jednal. Scénáře určují přístup, ne povinné nabídky. Při žádosti o konkrétní nákup nenahrazuj dostupné vyhledávání návodem, jak hledat."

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

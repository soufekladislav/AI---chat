#!/usr/bin/env python3
"""Synchronize actual Status in personal GitHub Project 17 using YOUR authenticated gh.
Dry-run default. Only existing items from this repository and explicit status labels.
No token in source, no adding items, no issue state changes.
"""
import argparse
import json
import subprocess
import sys
OWNER="soufekladislav"
REPO=OWNER+"/AI---chat"
PROJECT="17"
MAPPING={"status: done":"Done","status: in progress":"In progress","status: testing":"In review","status: ready":"Ready","status: todo":"Backlog"}

def gh(*args):
    return json.loads(subprocess.check_output(["gh",*args],text=True,encoding="utf-8"))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true",help="Actually update board Status")
    args=parser.parse_args()
    project=gh("project","view",PROJECT,"--owner",OWNER,"--format","json")
    if project.get("title")!="Fresh Chat" or not project.get("id"):
        raise RuntimeError("Unexpected project; no mutations.")
    fields=gh("project","field-list",PROJECT,"--owner",OWNER,"--limit","100","--format","json")["fields"]
    field=next(x for x in fields if x.get("name")=="Status")
    options={x["name"].casefold():x for x in field["options"]}
    if any(v.casefold() not in options for v in MAPPING.values()):
        raise RuntimeError("Unexpected Status options; no mutations.")
    issues=gh("issue","list","--repo",REPO,"--state","all","--limit","1000","--json","number,url,state,labels")
    desired={}
    for i in issues:
        status=[MAPPING[l["name"]] for l in i["labels"] if l["name"] in MAPPING]
        if len(status)!=1:
            if status:raise RuntimeError("Conflicting status labels on #"+str(i["number"]))
            continue
        if (i["state"]=="CLOSED")!=(status[0]=="Done"):
            raise RuntimeError("Issue state/status mismatch on #"+str(i["number"]))
        desired[i["url"].casefold()]=(i["number"],status[0])
    def items():
        data=gh("project","item-list",PROJECT,"--owner",OWNER,"--limit","1000","--format","json")
        if data.get("totalCount",len(data["items"]))>len(data["items"]):
            raise RuntimeError("Incomplete project listing; no mutations.")
        return {x["content"]["url"].casefold():x for x in data["items"] if isinstance(x.get("content"),dict) and x["content"].get("url")}
    old=items()
    if set(desired)-set(old):
        raise RuntimeError("Missing labelled issues in project: "+str([desired[u][0] for u in set(desired)-set(old)]))
    plan=[]
    for url,(n,status) in sorted(desired.items(),key=lambda x:x[1][0]):
        item=old[url];actual=item.get("status")
        print(f"#{n}: {actual or '(unset)'} -> {status}")
        if str(actual).casefold()!=status.casefold():
            plan.append((item["id"],status))
    print(f"{len(plan)} changes; {'APPLY' if args.apply else 'DRY RUN'}")
    if not args.apply:return
    for ident,status in plan:
        subprocess.run(["gh","project","item-edit","--id",ident,"--project-id",project["id"],"--field-id",field["id"],"--single-select-option-id",options[status.casefold()]["id"]],check=True)
    after=items()
    mismatches=[n for u,(n,s) in desired.items() if str(after.get(u,{}).get("status")).casefold()!=s.casefold()]
    if mismatches:raise RuntimeError("Verification failed: "+str(mismatches))
    print(f"Verified actual Status of {len(desired)} items.")
if __name__=="__main__":
    try:main()
    except (RuntimeError,KeyError,StopIteration,FileNotFoundError,subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}",file=sys.stderr);sys.exit(1)

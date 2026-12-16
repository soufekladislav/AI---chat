"""Real WordPress AJAX + MariaDB smoke; paid backend stubbed only."""
import json,sys,uuid,time,subprocess
from pathlib import Path
from http.cookies import SimpleCookie
import httpx
root=Path(sys.argv[1])
fixture=json.loads(Path(sys.argv[2]).read_text())
server=subprocess.Popen(["php","-S","127.0.0.1:8089","-t",str(root)],stdout=subprocess.DEVNULL,stderr=open("/tmp/fa-wp-server.log","w"))
origin="https://advisor.example.test"
url="http://127.0.0.1:8089/wp-admin/admin-ajax.php?action=fresh_advisor_rpc"
def check(res,code=200):
    assert res.status_code==code,(res.status_code,res.text[:1000])
    data=res.json();assert data["ok"]==(code==200),data
    return data
try:
    time.sleep(1)
    with httpx.Client(timeout=15) as client:
        headers={"Host":"advisor.example.test","Origin":origin}
        def rpc(op,actor=None,path=None,method="GET",body=None,cookies=None,expected=200,origin_override=None,status_mode=None):
            h=dict(headers)
            if origin_override:h["Origin"]=origin_override
            if status_mode:h["X-FA-Test-Status"]=status_mode
            if cookies:h["Cookie"]="; ".join(k+"="+v for k,v in cookies.items())
            payload={"op":op,"actor":actor,"path":path,"method":method,"body":body,"page_id":fixture["page"]}
            result=client.post(url,headers=h,json=payload)
            data=check(result,expected)
            client.cookies.clear()
            return result,data
        rpc("init",expected=403,origin_override="https://evil.example")
        first,guest=rpc("init")
        guest_cookie={"fresh_advisor_guest":first.cookies.get("fresh_advisor_guest")}
        assert guest_cookie["fresh_advisor_guest"]
        assert guest["config"]["guest"] and guest["config"]["brand"]["name"]=="Test Paja"
        assert guest["config"]["brand"]["theme"]=="dark"
        assert guest["config"]["brand"]["welcomeHtml"]=="<p><strong>Ahoj!</strong></p>"
        assert "Test header" in guest["config"]["brand"]["headerHtml"]
        assert "Test launcher" in guest["config"]["brand"]["launcherHtml"]
        assert guest["config"]["webSearch"] is False
        assert "secret" not in json.dumps(guest) and "engine_key" not in json.dumps(guest)
        assert guest["config"]["initial"]=={"conversations":[],"latest":None}
        actor=guest["actor"]
        _,thread=rpc("api",actor,"/api/conversations","POST",cookies=guest_cookie)
        cid=thread["id"]
        rid=str(uuid.uuid4())
        _,answer=rpc("api",actor,"/api/chat","POST",{"conversation_id":cid,"request_id":rid,"message":"Backpack"},guest_cookie)
        assert answer["reply"]=="Verified test answer"
        assert [x["role"] for x in answer["messages"]]==["user","assistant"]
        assert answer["messages"][-1]["content"]==answer["reply"]
        assert answer["meta"]["cards"][0]["title"].startswith("Public backpack")
        _,detail=rpc("api",actor,"/api/conversations/"+cid,cookies=guest_cookie)
        assert [x["role"] for x in detail["messages"]]==["user","assistant"]
        assert detail["messages"][-1]["meta"]["cards"]==answer["meta"]["cards"]
        _,restored=rpc("init",cookies=guest_cookie)
        assert restored["config"]["initial"]["latest"]["id"]==cid
        assert restored["config"]["initial"]["latest"]["messages"][-1]["content"]=="Verified test answer"
        assert restored["config"]["initial"]["latest"]["messages"][-1]["meta"]["cards"]==answer["meta"]["cards"]
        rpc("api",actor,"/api/chat","POST",{"conversation_id":cid,"request_id":rid,"message":"Backpack"},guest_cookie,409)
        # A transient central outage must not invalidate the WordPress actor.
        for mode in ("503","transport","invalid"):
            rpc("api",actor,"/api/context",cookies=guest_cookie,expected=503,status_mode=mode)
            rpc("init",cookies=guest_cookie,expected=503,status_mode=mode)
            _,during=rpc("api",actor,"/api/conversations/"+cid,cookies=guest_cookie)
            assert during["messages"]==answer["messages"]
        rpc("api",actor,"/api/context",cookies=guest_cookie,expected=403,status_mode="403")
        rpc("api",actor,"/api/context",cookies=guest_cookie)
        other_res,other=rpc("init")
        other_cookie={"fresh_advisor_guest":other_res.cookies.get("fresh_advisor_guest")}
        assert other["config"]["initial"]["latest"] is None
        rpc("api",other["actor"],"/api/conversations/"+cid,cookies=other_cookie,expected=404)
        rpc("api",actor,"/api/conversations/"+cid,cookies=other_cookie,expected=403)
        # Exercise the actual WordPress login, including PHP's cookie encoding.
        login=client.post("http://127.0.0.1:8089/wp-login.php",headers={"Host":"advisor.example.test","Origin":origin,"Cookie":"wordpress_test_cookie=WP%20Cookie%20check"},data={"log":"advisoradmin","pwd":"Test-only-password-12345","wp-submit":"Log In","redirect_to":origin+"/wp-admin/","testcookie":"1"},follow_redirects=False)
        assert login.status_code in (302,303),(login.status_code,login.text[:500])
        auth={}
        for value in login.headers.get_list("set-cookie"):
            parsed=SimpleCookie();parsed.load(value)
            for name,morsel in parsed.items():
                if morsel.value and (name.startswith("wordpress_sec_") or name.startswith("wordpress_logged_in_")):auth[name]=morsel.value
        assert any(k.startswith("wordpress_logged_in_") for k in auth),list(auth)
        client.cookies.clear()
        member_cookies={**auth,**guest_cookie}
        _,member=rpc("init",cookies=member_cookies)
        assert not member["config"]["guest"],member
        assert member["config"]["canClaimGuest"],member
        member_actor=member["actor"]
        rpc("api",member_actor,"/api/advisor/claim","POST",{"confirmed":False},member_cookies,403)
        _,moved=rpc("api",member_actor,"/api/advisor/claim","POST",{"confirmed":True},member_cookies)
        assert moved["moved"]==1
        _,detail=rpc("api",member_actor,"/api/conversations/"+cid,cookies=member_cookies)
        assert detail["messages"][-1]["content"]=="Verified test answer"
        rpc("api",actor,"/api/conversations/"+cid,cookies=guest_cookie,expected=404)
        rpc("api",member_actor,"/api/conversations/"+cid,"PATCH",{"archived":True},member_cookies)
        _,archived=rpc("api",member_actor,"/api/conversations?archived=1",cookies=member_cookies)
        assert archived["conversations"][0]["id"]==cid
        rpc("api",member_actor,"/api/conversations/"+cid,"DELETE",cookies=member_cookies)
        rpc("api",member_actor,"/api/conversations/"+cid,cookies=member_cookies,expected=404)
        print("WP AJAX smoke OK: origin, two guests, actual WP login, transfer, source ACL, storage, archive/delete")
finally:
    server.terminate();server.wait(timeout=5)

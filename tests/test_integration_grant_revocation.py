import copy
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import integration_grant_revocation as m

NOW=datetime(2026,12,4,4,0,tzinfo=timezone.utc)
CFG={"repository":m.REPO,"target":"main","integrator_ids":[42],
     "authorization":{"mode":"issue-comment","issue_number":48,"issue_id":m.ISSUE_ID,"allowed_app_ids":[None,123]}}
def comment(cid,body,user=42,app=123,created="2026-12-04T03:30:00Z"):
    return {"id":cid,"body":body,"user":{"id":user,"type":"User","login":"owner"},
            "author_association":"OWNER","performed_via_github_app":None if app is None else {"id":app},
            "issue_url":m.ROOT+"/issues/48","url":m.ROOT+"/issues/comments/"+str(cid),
            "created_at":created,"updated_at":created}
def command(data):
    return m.MARKER+json.dumps(data)
class API:
    root=m.ROOT
    def __init__(self,rows):
        self.rows=rows
        self.deletes=[]
        self.posts=[]
        self.fail_delete=False
        self.fail_post=False
        self.after_post=None
    def get(self,path):
        if path=="/issues/48":
            return {"id":m.ISSUE_ID,"number":48,"repository_url":m.ROOT,
                    "url":m.ROOT+path,"state":"open","comments":len(self.rows)}
        cid=int(path.rsplit("/",1)[1])
        if cid not in self.rows:
            raise HTTPError(m.ROOT+path,404,"missing",None,None)
        return copy.deepcopy(self.rows[cid])
    def pages(self,path):
        assert path=="/issues/48/comments"
        return copy.deepcopy(list(self.rows.values()))
    def checkpoint(self,a):
        self.posts.append(a)
        c=comment(90,m.ATTEMPT+m.grants.canonical(a),m.BOT_ID,15368)
        c["user"].update(type="Bot",login="github-actions[bot]")
        self.rows[90]=c
        if self.after_post:
            self.after_post()
        if self.fail_post:
            raise OSError("lost")
        return copy.deepcopy(c)
    def delete_grant(self,cid):
        self.deletes.append(cid)
        if self.fail_delete:
            raise OSError("lost")
        del self.rows[cid]

class RevocationTests(unittest.TestCase):
    def setUp(self):
        self.binding={"repository":m.REPO,"target":"main","pr":75,"head":"a"*40,"base":"b"*40,
                      "candidate":"c"*40,"tree":"d"*40,"scope":"1"*64,"paths":"2"*64,"policy":"3"*64}
        self.grant=comment(10,m.grants.MARKER+json.dumps({"intent":"merge","binding":self.binding,
            "expires":"2026-12-04T05:00:00Z","review":{"mode":"fresh-context","scope":"fixture",
            "checks":["review"],"exceptions":[]}}))
        self.request={"intent":"revoke","repository":m.REPO,"issue_number":48,"issue_id":m.ISSUE_ID,
                      "grant_id":10,"grant_digest":m.digest(self.grant["body"]),"expires":"2026-12-04T05:00:00Z"}
        self.req=comment(20,command(self.request))
        self.other=comment(15,"ordinary discussion")
        self.api=API({10:self.grant,15:self.other,20:self.req})
    def run_once(self,**kw):
        return m.run_once(self.api,self.api,CFG,lambda:None,clock=lambda:NOW,pause=lambda _:None,**kw)
    def refresh(self):
        self.req["body"]=command(self.request)
    def test_exact_deletion_and_replay(self):
        self.assertEqual(self.run_once()["state"],"revoked")
        self.assertEqual(self.api.deletes,[10])
        self.assertEqual(self.api.rows[15],self.other)
        self.assertEqual(self.api.rows[20],self.req)
        self.assertEqual(self.run_once()["state"],"absent-confirmed")
        self.assertEqual(len(self.api.posts),1)
        self.assertEqual(self.api.deletes,[10])
    def test_request_authentication(self):
        for key,value in (("user",{"id":43,"type":"User"}),("performed_via_github_app",{"id":321}),
                          ("updated_at","2026-12-04T03:31:00Z"),("author_association","NONE"),
                          ("issue_url",m.ROOT+"/issues/49")):
            old=self.req[key];self.req[key]=value
            self.assertEqual(self.run_once()["state"],"invalid-or-expired-request")
            self.req[key]=old
        self.assertEqual(self.api.deletes,[])
    def test_wrong_scope_digest_and_expiry(self):
        for key,value in (("repository","other/repo"),("issue_id",1),("issue_number",49),
                          ("expires","2026-12-04T03:59:00Z"),("grant_id",20)):
            old=self.request[key];self.request[key]=value;self.refresh()
            self.assertEqual(self.run_once()["state"],"invalid-or-expired-request")
            self.request[key]=old
        self.request["grant_digest"]="f"*64;self.refresh()
        self.assertEqual(self.run_once()["state"],"hold-invalid-target")
        self.assertEqual(self.api.deletes,[])
    def test_ordinary_comment_never_deleted(self):
        self.request.update(grant_id=15,grant_digest=m.digest(self.other["body"]));self.refresh()
        self.assertEqual(self.run_once()["state"],"hold-invalid-target")
        self.assertEqual(self.api.posts,[])
    def test_edited_or_wrong_repo_grant(self):
        self.grant["updated_at"]="2026-12-04T03:31:00Z"
        self.assertEqual(self.run_once()["state"],"hold-invalid-target")
        self.grant["updated_at"]=self.grant["created_at"]
        self.grant["body"]=self.grant["body"].replace(m.REPO,"other/repo")
        self.request["grant_digest"]=m.digest(self.grant["body"]);self.refresh()
        self.assertEqual(self.run_once()["state"],"hold-invalid-target")
    def test_lost_checkpoint_response_blocks_retry(self):
        self.api.fail_post=True
        self.assertEqual(self.run_once()["state"],"hold-checkpoint-or-input-uncertain")
        self.assertEqual(self.run_once()["state"],"hold-prior-attempt")
        self.assertEqual(self.api.deletes,[])
        self.assertEqual(len(self.api.posts),1)
    def test_lost_delete_response_blocks_retry(self):
        self.api.fail_delete=True
        self.assertEqual(self.run_once()["state"],"hold-delete-uncertain")
        self.assertEqual(self.run_once()["state"],"hold-prior-attempt")
        self.assertEqual(self.api.deletes,[10])
    def test_lost_delete_response_with_absence(self):
        def lost(cid):
            self.api.deletes.append(cid);del self.api.rows[cid];raise OSError("lost")
        self.api.delete_grant=lost
        self.assertEqual(self.run_once()["state"],"absent-confirmed-after-uncertain-delete")
        self.assertEqual(self.run_once()["state"],"absent-confirmed")
        self.assertEqual(self.api.deletes,[10])
    def test_target_or_request_changed_after_checkpoint(self):
        self.api.after_post=lambda:self.grant.update(body="changed")
        self.assertEqual(self.run_once()["state"],"hold-checkpoint-or-input-uncertain")
        self.assertEqual(self.api.deletes,[])
    def test_untrusted_receipt_cannot_authorize_delete(self):
        self.api.after_post=lambda:self.api.rows[90]["user"].update(type="User")
        self.assertEqual(self.run_once()["state"],"hold-checkpoint-or-input-uncertain")
        self.assertEqual(self.api.deletes,[])
    def test_event_only_selects_native_request(self):
        self.assertEqual(self.run_once(request_id=15)["state"],"idle")
        self.assertEqual(self.run_once(request_id=20)["state"],"revoked")
    def test_list_detail_and_post_metadata_variation(self):
        # Hosted #48: list contains nested app.client_id; direct GET omits it.
        # POST checkpoint can also differ in harmless API decoration.
        original_pages=self.api.pages
        original_checkpoint=self.api.checkpoint
        def pages(path):
            rows=original_pages(path)
            for row in rows:
                app=row["performed_via_github_app"]
                if app is not None:
                    app["client_id"]="list-only"
                row["user"]["avatar_url"]="list-only"
            return rows
        def checkpoint(a):
            row=original_checkpoint(a)
            row["performed_via_github_app"]["client_id"]="post-only"
            return row
        self.api.pages=pages
        self.api.checkpoint=checkpoint
        self.assertEqual(self.run_once()["state"],"revoked")
        self.assertEqual(self.api.deletes,[10])
        self.assertEqual(self.api.rows[15],self.other)
        self.assertEqual(self.run_once()["state"],"absent-confirmed")
        self.assertEqual(self.api.deletes,[10])

    def test_only_authenticated_native_bot_transaction_association_can_change(self):
        row=comment(90,"tyr-native-integration:v1 {}",m.BOT_ID,15368)
        row["user"].update(type="Bot",login="github-actions[bot]")
        row["author_association"]="NONE"
        changed=dict(row,author_association="CONTRIBUTOR")
        self.assertTrue(m.same_comment(row,changed))
        self.assertTrue(m.same_inventory({90:row},{90:changed}))
        for key,value in (("user",dict(row["user"],id=42)),
                          ("user",dict(row["user"],type="User")),
                          ("user",dict(row["user"],login="other")),
                          ("performed_via_github_app",None),
                          ("performed_via_github_app",{"id":1144995}),
                          ("body","unrelated comment"),
                          ("issue_url",m.ROOT+"/issues/49"),
                          ("updated_at","2026-12-04T03:31:00Z")):
            a=dict(row,**{key:value})
            self.assertFalse(m.same_comment(a,dict(a,author_association="CONTRIBUTOR")))
        self.assertFalse(m.same_comment(row,dict(changed,body=row["body"]+" ")))
        self.assertFalse(m.same_comment(row,dict(changed,author_association="OWNER")))
        self.assertFalse(m.same_comment(dict(self.grant,author_association="NONE"),
                                        dict(self.grant,author_association="CONTRIBUTOR")))
        rev=dict(row,body=m.ATTEMPT+"{}")
        self.assertTrue(m.same_comment(rev,dict(rev,author_association="CONTRIBUTOR")))

    def test_projection_retains_security_fields_and_exact_body(self):
        original=copy.deepcopy(self.grant)
        changes=[("id",True),("id",11),("issue_url",m.ROOT+"/issues/49"),
                 ("url",m.ROOT+"/issues/comments/11"),("body",original["body"]+" "),
                 ("created_at","2026-12-04T03:31:00Z"),("updated_at","2026-12-04T03:31:00Z"),
                 ("author_association","NONE"),("user",dict(original["user"],id=43)),
                 ("user",dict(original["user"],type="Bot")),("user",dict(original["user"],login="other")),
                 ("performed_via_github_app",None),("performed_via_github_app",{"id":321}),
                 ("performed_via_github_app",{"id":True}),("performed_via_github_app",{}),
                 ("performed_via_github_app","unknown")]
        for key,value in changes:
            with self.subTest(key=key,value=value):
                self.assertFalse(m.same_comment(original,dict(original,**{key:value})))
        missing=dict(original)
        del missing["performed_via_github_app"]
        self.assertFalse(m.same_comment(original,missing))
        self.assertFalse(m.same_comment(dict(original,performed_via_github_app=None),missing))

    def test_direct_security_drift_before_checkpoint(self):
        original_get=self.api.get
        for cid,field,value,stage in (
            (20,"body",self.req["body"]+" ","pre-attempt-request"),
            (10,"performed_via_github_app",None,"pre-attempt-target"),
            (10,"user",dict(self.grant["user"],id=43),"pre-attempt-target")):
            def get(path):
                row=original_get(path)
                if path=="/issues/comments/"+str(cid):
                    row[field]=value
                return row
            self.api.get=get
            out=self.run_once()
            self.assertEqual(out["state"],"hold-pre-attempt")
            self.assertEqual(out["stage"],stage)
            self.assertEqual(self.api.posts,[])
            self.assertEqual(self.api.deletes,[])

    def test_inventory_change_before_attempt_preserved(self):
        original_pages=self.api.pages
        calls=0
        def pages(path):
            nonlocal calls
            calls+=1
            rows=original_pages(path)
            if calls==2:
                next(r for r in rows if r["id"]==15)["body"]="edited ordinary discussion"
            return rows
        self.api.pages=pages
        out=self.run_once()
        self.assertEqual(out["state"],"hold-pre-attempt")
        self.assertEqual(out["stage"],"pre-attempt-inventory")
        self.assertEqual(self.api.posts,[])
        self.assertEqual(self.api.deletes,[])

    def test_security_drift_after_checkpoint_does_not_delete_or_retry(self):
        original_get=self.api.get
        def get(path):
            row=original_get(path)
            if self.api.posts and path=="/issues/comments/10":
                del row["performed_via_github_app"]
            return row
        self.api.get=get
        out=self.run_once()
        self.assertEqual(out["state"],"hold-checkpoint-or-input-uncertain")
        self.assertEqual(out["stage"],"pre-delete-target")
        self.assertEqual(self.run_once()["state"],"hold-prior-attempt")
        self.assertEqual(self.api.deletes,[])
        self.assertEqual(len(self.api.posts),1)

    def test_checkpoint_bot_login_drift_in_direct_read(self):
        original_get=self.api.get
        def get(path):
            row=original_get(path)
            if path=="/issues/comments/90":
                row["user"]["login"]="other[bot]"
            return row
        self.api.get=get
        out=self.run_once()
        self.assertEqual(out["state"],"hold-checkpoint-or-input-uncertain")
        self.assertEqual(out["stage"],"checkpoint-readback")
        self.assertEqual(self.api.deletes,[])

    def test_initial_inventory_stage_is_safe(self):
        def unavailable(path):
            raise OSError("private response")
        self.api.pages=unavailable
        with self.assertRaises(m.StageStop) as caught:
            self.run_once()
        self.assertEqual(caught.exception.stage,"initial-inventory")
        self.assertNotIn("private response",str(caught.exception))
        self.assertEqual(self.api.deletes,[])

    def test_post_delete_count_lag_converges_without_second_delete(self):
        get=self.api.get
        reads=0
        def lag(path):
            nonlocal reads
            row=get(path)
            if self.api.deletes and path=="/issues/48":
                reads+=1
                if reads==1:
                    row["comments"]+=1
            return row
        self.api.get=lag
        out=self.run_once()
        self.assertEqual(out["state"],"revoked")
        self.assertEqual(out["readback_attempts"],2)
        self.assertEqual(self.api.deletes,[10])
        self.assertEqual(len(self.api.posts),1)
        self.assertEqual(self.run_once()["state"],"absent-confirmed")
        self.assertEqual(self.api.deletes,[10])

    def test_post_delete_list_lag_converges(self):
        pages=self.api.pages
        get=self.api.get
        stale=True
        def lag_pages(path):
            nonlocal stale
            rows=pages(path)
            if self.api.deletes and stale:
                stale=False
                rows.append(copy.deepcopy(self.grant))
            return rows
        def lag_count(path):
            row=get(path)
            if self.api.deletes and stale and path=="/issues/48":
                row["comments"]+=1
            return row
        self.api.pages=lag_pages
        self.api.get=lag_count
        out=self.run_once()
        self.assertEqual(out["state"],"revoked")
        self.assertEqual(out["readback_attempts"],2)
        self.assertEqual(self.api.deletes,[10])

    def test_permanent_count_mismatch_holds_then_read_only_replay(self):
        get=self.api.get
        def mismatch(path):
            row=get(path)
            if self.api.deletes and path=="/issues/48":
                row["comments"]+=1
            return row
        self.api.get=mismatch
        out=self.run_once()
        self.assertEqual(out["state"],"hold-delete-readback")
        self.assertEqual(out["stage"],"inventory-count-mismatch")
        self.assertEqual(out["readback_attempts"],3)
        self.assertEqual(self.api.deletes,[10])
        self.api.get=get
        replay=self.run_once()
        self.assertEqual(replay["state"],"absent-confirmed")
        self.assertEqual(self.api.deletes,[10])
        self.assertEqual(len(self.api.posts),1)

    def test_404_alone_never_proves_absence(self):
        get=self.api.get
        def hidden(path):
            if self.api.deletes and path=="/issues/comments/10":
                raise HTTPError(m.ROOT+path,404,"secret response",None,None)
            return get(path)
        self.api.get=hidden
        self.api.delete_grant=lambda cid:self.api.deletes.append(cid)
        out=self.run_once()
        self.assertEqual(out["state"],"hold-delete-readback")
        self.assertEqual(out["stage"],"absence-target-listed")
        self.assertEqual(out["readback_attempts"],3)
        self.assertEqual(self.run_once()["state"],"hold-prior-attempt")
        self.assertEqual(self.api.deletes,[10])

    def test_direct_status_and_final_visibility_are_distinguished(self):
        get=self.api.get
        def denied(path):
            if self.api.deletes and path=="/issues/comments/10":
                raise HTTPError(m.ROOT+path,403,"private response",None,None)
            return get(path)
        self.api.get=denied
        out=self.run_once()
        self.assertEqual(out["stage"],"absence-direct-http-403")
        self.assertNotIn("private response",str(out))
        self.assertEqual(self.api.deletes,[10])
        calls=0
        def contradictory(path):
            nonlocal calls
            if path=="/issues/comments/10":
                calls+=1
                if calls%2==0:
                    return self.grant
            return get(path)
        self.api.get=contradictory
        out=self.run_once()
        self.assertEqual(out["state"],"hold-absence-unknown")
        self.assertEqual(out["stage"],"absence-final-direct-visible")
        self.assertEqual(self.api.deletes,[10])

    def test_same_count_different_membership_cannot_prove_absence(self):
        pages=self.api.pages
        calls=0
        def unstable(path):
            nonlocal calls
            rows=pages(path)
            if self.api.deletes:
                calls+=1
                if calls%2==0:
                    next(r for r in rows if r["id"]==15)["body"]="changed"
            return rows
        self.api.pages=unstable
        out=self.run_once()
        self.assertEqual(out["state"],"hold-delete-readback")
        self.assertEqual(out["stage"],"absence-inventory-changed")
        self.assertEqual(self.api.deletes,[10])

    def test_missing_checkpoint_after_delete_holds(self):
        delete=self.api.delete_grant
        def lost_checkpoint(cid):
            delete(cid)
            del self.api.rows[90]
        self.api.delete_grant=lost_checkpoint
        out=self.run_once()
        self.assertEqual(out["state"],"hold-delete-readback")
        self.assertEqual(out["stage"],"absence-checkpoint-missing-or-changed")
        self.assertEqual(self.api.deletes,[10])
        self.assertEqual(len(self.api.posts),1)

    def test_uncertain_delete_with_transient_direct_visibility(self):
        get=self.api.get
        checks=0
        def visible(path):
            nonlocal checks
            if self.api.deletes and path=="/issues/comments/10":
                checks+=1
                if checks==1:
                    return self.grant
            return get(path)
        def lost(cid):
            self.api.deletes.append(cid)
            del self.api.rows[cid]
            raise OSError("lost response")
        self.api.get=visible
        self.api.delete_grant=lost
        out=self.run_once()
        self.assertEqual(out["state"],"absent-confirmed-after-uncertain-delete")
        self.assertEqual(out["readback_attempts"],2)
        self.assertEqual(self.api.deletes,[10])

    def test_wrong_control_issue(self):
        with self.assertRaises(ValueError):
            m.config(dict(CFG,authorization=dict(CFG["authorization"],issue_id=1)))

if __name__=="__main__":
    unittest.main()

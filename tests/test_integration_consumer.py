"""Repository-local consumer packaging tests, with no network or real writes."""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import integration_consumer as consumer
import integration_native_clean as clean
import integration_native_profile as profiles
import integration_grant_revocation as rev
import provision_native_integration as provision
import repository_settings_mirror as mirror
import test_integration_native_profile as fixtures
import test_integration_native_clean as native_fixtures
import test_integration_grant_revocation as rev_fixtures

REPO=fixtures.REPO
PIN="1"*40
BASE="a"*40
ROOT=Path(__file__).resolve().parents[1]

def settings(value=None):
    entry=native_fixtures.merge_setting_receipt()
    entry.update(authorization="https://github.com/"+REPO+"/issues/12",
                 evidence="https://github.com/"+REPO+"/issues/12#issuecomment-100")
    entries={"repository.allow_merge_commit":entry}
    if value is not None:
        entries["actions.variable.TYR_NATIVE_INTEGRATION_ENABLED"]=dict(entry,value=value)
    return mirror.render({"schema":1,"repository":REPO,"settings":entries},REPO)

def setup():
    f=fixtures.ConsumerControllerTests()
    f.setUp()
    cfg=f.cfg
    policy=f.policy
    policy.update(schema=1,dashboard_issue=11,packwiz_targets=[],publishers=["heatwaveqc"],
                  queue_workflow="integration-inventory.yml",candidate_workflow="module-ci.yml",
                  receipt_policy={"main":{"job":fixtures.CONTEXT,"steps":fixtures.STEPS,
                                          "fields":["identity","freshness"]}})
    env=fixtures.config()[2]
    env.update(GITHUB_SHA=BASE,GITHUB_EVENT_NAME="workflow_dispatch",GITHUB_ACTOR="owner",
               GITHUB_ACTOR_ID="42",GITHUB_RUN_ID="70",GITHUB_RUN_ATTEMPT="1",
               GITHUB_TRIGGERING_ACTOR="owner",TYR_NATIVE_INTEGRATION_ENABLED="false")
    event={"repository":{"full_name":REPO,"id":123456,"default_branch":"main"},
           "sender":{"id":42,"login":"owner"},"inputs":{"operation":"observe"}}
    f.api.responses["/git/ref/heads/main"]={"object":{"sha":BASE}}
    return f,cfg,policy,env,event

class StartupTests(unittest.TestCase):
    def setUp(self):
        self.f,self.cfg,self.policy,self.env,self.event=setup()
        self.p=self.f.profile
        self.api=self.f.api

    def test_mode_variable_and_mirror_must_agree(self):
        consumer.operation_enabled("observe",self.cfg,self.env,settings(),self.p)
        with self.assertRaises(ValueError):
            consumer.operation_enabled("execute",self.cfg,self.env,settings("true"),self.p)
        self.env["TYR_NATIVE_INTEGRATION_ENABLED"]="true"
        consumer.operation_enabled("execute",self.cfg,self.env,settings("true"),self.p)
        for value in (None,"false",True):
            with self.subTest(value=value),self.assertRaises(ValueError):
                consumer.operation_enabled("execute",self.cfg,self.env,settings(value),self.p)
        with self.assertRaises(ValueError):
            consumer.operation_enabled("execute",dict(self.cfg,mode="shadow"),self.env,settings("true"),self.p)
        for op in ("observe","revoke"):
            with self.assertRaises(ValueError):
                consumer.operation_enabled(op,self.cfg,self.env,settings("true"),self.p)

    def test_trusted_manual_operation_and_current_default_branch(self):
        consumer.trust(self.api,self.cfg,self.p,self.env,self.event,"observe")
        with self.assertRaises(ValueError):
            consumer.trust(self.api,self.cfg,self.p,self.env,self.event,"execute")
        self.api.responses["/git/ref/heads/main"]["object"]["sha"]="f"*40
        with self.assertRaises(ValueError):
            consumer.trust(self.api,self.cfg,self.p,self.env,self.event,"observe")

    def test_schedule_uses_native_run_and_daily_or_revocation_cadence(self):
        self.env["GITHUB_EVENT_NAME"]="schedule"
        self.api.responses["/actions/workflows/native-clean.yml"]={
            "id":19,"path":".github/workflows/native-clean.yml","state":"active"}
        actor={"id":42,"login":"owner"}
        self.api.responses["/actions/runs/70"]={
            "id":70,"run_attempt":1,"event":"schedule","head_branch":"main","head_sha":BASE,
            "path":".github/workflows/native-clean.yml","workflow_id":19,"status":"in_progress",
            "repository":self.event["repository"],"head_repository":self.event["repository"],
            "actor":actor,"triggering_actor":actor}
        consumer.trust(self.api,self.cfg,self.p,self.env,{"schedule":consumer.DAILY},"observe")
        consumer.trust(self.api,self.cfg,self.p,self.env,{"schedule":consumer.REVOCATION},"revoke")
        with self.assertRaises(ValueError):
            consumer.trust(self.api,self.cfg,self.p,self.env,{"schedule":consumer.REVOCATION},"execute")
        self.api.responses["/actions/runs/70"]["head_repository"]={"id":123456,"full_name":"other/repo"}
        with self.assertRaises(ValueError):
            consumer.trust(self.api,self.cfg,self.p,self.env,{},"observe")

    def test_workflow_completion_is_wakeup_not_authority(self):
        self.env["GITHUB_EVENT_NAME"]="workflow_run"
        self.event.update(action="completed",workflow_run={
            "status":"completed","event":"pull_request","path":self.p.path,
            "workflow_id":self.p.workflow_id,"head_repository":self.event["repository"]})
        consumer.trust(self.api,self.cfg,self.p,self.env,self.event,"observe")
        for key,value in (("workflow_id",999),("path",".github/workflows/other.yml"),
                          ("event","workflow_dispatch"),
                          ("head_repository",dict(self.event["repository"],id=999))):
            old=self.event["workflow_run"][key]
            self.event["workflow_run"][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                consumer.trust(self.api,self.cfg,self.p,self.env,self.event,"observe")
            self.event["workflow_run"][key]=old

    def test_observer_cannot_create_writer_and_execution_requires_trust(self):
        with patch.object(clean,"baseline",return_value="baseline"), \
             patch.object(clean,"records",return_value=({},set())), \
             patch.object(clean.grants,"issue_identity",return_value=0), \
             patch.object(clean,"run_once",return_value={"state":"shadow"}) as execute:
            got=consumer.run(self.api,self.cfg,self.policy,self.p,self.cfg,{},self.env,self.event,
                             "observe",read_log=lambda _:b"")
            self.assertEqual(got,{"state":"shadow"})
            self.assertIsNone(execute.call_args.kwargs["writer"])
            self.assertTrue(execute.call_args.kwargs["observe_only"])
            writer=Mock()
            with self.assertRaises(ValueError):
                consumer.run(self.api,self.cfg,self.policy,self.p,self.cfg,{},self.env,self.event,
                             "observe",read_log=lambda _:b"",writer_factory=writer)
            writer.assert_not_called()
            with self.assertRaises(ValueError):
                consumer.run(self.api,self.cfg,self.policy,self.p,self.cfg,{},self.env,self.event,
                             "execute",read_log=lambda _:b"",writer_factory=writer)
            writer.assert_not_called()

    def test_comment_wakeup_requires_local_exact_immutable_command(self):
        from datetime import datetime,timezone
        now=datetime(2026,12,4,4,tzinfo=timezone.utc)
        self.env["GITHUB_EVENT_NAME"]="issue_comment"
        self.cfg["integrator_ids"]=[42]
        self.cfg["authorization"]["allowed_app_ids"]=[None]
        row=rev_fixtures.comment(20,clean.REFRESH_MARKER+json.dumps({
            "intent":"observe","repository":REPO,"issue_id":8765432,
            "expires":"2026-12-04T05:00:00Z"}),app=None)
        row["issue_url"]=self.p.root+"/issues/12"
        row["url"]=self.p.root+"/issues/comments/20"
        self.api.responses["/issues/comments/20"]=row
        self.event.update(action="created",issue={"number":12,"id":8765432},comment=copy.deepcopy(row))
        self.assertEqual(consumer.trust(self.api,self.cfg,self.p,self.env,self.event,"observe",clock=lambda:now),20)
        self.api.responses["/issues/comments/20"]["updated_at"]="2026-12-04T03:31:00Z"
        with self.assertRaises(ValueError):
            consumer.trust(self.api,self.cfg,self.p,self.env,self.event,"observe",clock=lambda:now)

class LocalRevocationTests(unittest.TestCase):
    def setUp(self):
        self.f,self.cfg,self.policy,self.env,self.event=setup()
        self.p=self.f.profile
        self.cfg["integrator_ids"]=[42]
        self.cfg["authorization"]["allowed_app_ids"]=[None,123]
        old=rev_fixtures.RevocationTests()
        old.setUp()
        root=self.p.root
        def localize(row):
            row=copy.deepcopy(row)
            row["issue_url"]=root+"/issues/12"
            row["url"]=root+"/issues/comments/"+str(row["id"])
            return row
        grant=localize(old.grant)
        grant["body"]=grant["body"].replace(rev.REPO,REPO)
        request=dict(old.request,repository=REPO,issue_number=12,issue_id=8765432,
                     grant_digest=rev.digest(grant["body"]))
        req=localize(old.req)
        req["body"]=rev.MARKER+json.dumps(request)
        class API(rev_fixtures.API):
            def get(inner,path):
                if path=="/issues/12":
                    return {"id":8765432,"number":12,"repository_url":root,
                            "url":root+path,"state":"open","comments":len(inner.rows)}
                return super().get(path)
            def pages(inner,path):
                if path!="/issues/12/comments":
                    raise AssertionError("wrong ledger")
                return copy.deepcopy(list(inner.rows.values()))
            def checkpoint(inner,a):
                inner.posts.append(a)
                c=localize(rev_fixtures.comment(90,rev.ATTEMPT+rev.grants.canonical(a),rev.BOT_ID,15368))
                c["user"].update(type="Bot",login="github-actions[bot]")
                c["author_association"]="NONE"
                inner.rows[90]=dict(c,author_association="CONTRIBUTOR")
                if inner.fail_post:
                    raise OSError("lost")
                return c
        self.api=API({10:grant,15:localize(old.other),20:req})
        self.api.root=root

    def once(self):
        return rev.run_once(self.api,self.api,self.cfg,lambda:None,
                            clock=lambda:rev_fixtures.NOW,pause=lambda _:None,profile=self.p)

    def test_consumer_delete_readback_association_and_replay(self):
        self.assertEqual(self.once()["state"],"revoked")
        self.assertEqual(self.once()["state"],"absent-confirmed")
        self.assertEqual(self.api.deletes,[10])
        self.assertEqual(len(self.api.posts),1)
        self.assertEqual(set(self.api.rows),{15,20,90})

    def test_cross_repo_and_uncertain_checkpoint_never_delete(self):
        original=self.api.rows[20]["body"]
        self.api.rows[20]["body"]=original.replace(REPO,rev.REPO)
        self.assertEqual(self.once()["state"],"invalid-or-expired-request")
        self.api.rows[20]["body"]=original
        self.api.fail_post=True
        self.assertEqual(self.once()["state"],"hold-checkpoint-or-input-uncertain")
        self.assertEqual(self.once()["state"],"hold-prior-attempt")
        self.assertEqual(self.api.deletes,[])
        self.assertEqual(len(self.api.posts),1)

    def test_revocation_writer_routes_stay_local(self):
        a=rev.API("not-a-real-token",profile=self.p,issue_number=12)
        self.assertEqual(a.root,self.p.root)
        with patch.object(a.opener,"open") as send:
            for path,method in (("/issues/48/comments","POST"),("/pulls/9/merge","PUT"),
                                ("/git/refs/heads/main","PATCH"),("/issues/48","GET")):
                with self.assertRaises(ValueError):
                    a.exchange(path,method)
            send.assert_not_called()

class ProvisionTests(unittest.TestCase):
    def test_generator_is_deterministic_and_neutral_by_default(self):
        f,cfg,policy,env,event=setup()
        cfg["mode"]="shadow"
        args=(cfg,policy,{"#12":[]},settings(),{"module-ci.yml":"Module CI"},PIN)
        a=provision.render(*args)
        self.assertEqual(a,provision.render(*args))
        caller=a[provision.CALLER]
        self.assertNotIn("@@",caller)
        for operation in consumer.OPERATIONS:
            self.assertEqual(caller.count("reusable-native-"+operation+".yml@"+PIN),1)
        self.assertNotIn("reusable-native-integration.yml",caller)
        self.assertEqual(caller.count("tooling_sha: '"+PIN+"'"),3)
        self.assertEqual(caller.count("group: tyr-native-integration-local"),3)
        self.assertEqual(caller.count("github.event.issue.id == 8765432"),3)
        self.assertIn("workflows: [\"Module CI\"]",caller)
        self.assertIn("cron: '17 7 * * *'",caller)
        self.assertIn("cron: '5,35 * * * *'",caller)
        self.assertNotIn("secrets: inherit",caller)
        self.assertEqual(json.loads(a[".github/native-clean.json"])["mode"],"shadow")
        with self.assertRaises(ValueError):
            provision.render(cfg,policy,{},settings("true"),{"module-ci.yml":"Module CI"},PIN)
        with self.assertRaises(ValueError):
            provision.render(cfg,policy,{},settings(),{"module-ci.yml":"Module CI"},"2"*40)

    def test_generator_rejects_stale_ordinary_workflow_projection(self):
        import copy
        f,cfg,policy,env,event=setup()
        cfg["mode"]="shadow"
        stale=copy.deepcopy(policy)
        target=cfg["target"]
        workflow=cfg["native_profile"]["gates"][0]["workflow"]
        old=stale["ordinary_policy"][target]["workflows"][workflow]["blob"]
        stale["ordinary_policy"][target]["workflows"][workflow]["blob"]="e"*40 if old!="e"*40 else "f"*40
        with self.assertRaisesRegex(ValueError,"ordinary gate policy mismatch"):
            provision.render(cfg,stale,{},settings(),{workflow:"Module CI"},PIN)
        provision.render(cfg,policy,{},settings(),{workflow:"Module CI"},PIN)

    def test_reusable_workflow_capabilities_are_separate_and_pinned(self):
        import re
        f,cfg,policy,env,event=setup()
        cfg["mode"]="shadow"
        caller=provision.render(cfg,policy,{},settings(),{"module-ci.yml":"Module CI"},PIN)[provision.CALLER]
        expected={
            "observe":{"contents":"read","actions":"read","checks":"read","pull-requests":"read","issues":"read"},
            "execute":{"contents":"write","actions":"read","checks":"read","pull-requests":"write","issues":"write"},
            "revoke":{"contents":"read","actions":"read","issues":"write"},
        }
        def jobs(text):
            parts=re.split(r"(?m)^  ([A-Za-z0-9_-]+):$",text.split("\njobs:\n",1)[1])
            return dict(zip(parts[1::2],parts[2::2]))
        def permissions(block):
            match=re.search(r"(?m)^    permissions:\n((?:      [a-z-]+: (?:read|write)\n)+)",block)
            self.assertIsNotNone(match)
            pairs=re.findall(r"(?m)^      ([a-z-]+): (read|write)$",match.group(1))
            self.assertEqual(len(pairs),len(dict(pairs)))
            return dict(pairs)
        def check(operation,caller_job,reusable):
            self.assertIn("\npermissions: {}\njobs:",reusable)
            self.assertEqual(set(jobs(reusable)),{operation})
            self.assertNotIn("inputs.operation",reusable)
            self.assertNotIn("secrets: inherit",caller_job)
            callee=jobs(reusable)[operation]
            self.assertEqual(permissions(caller_job),expected[operation])
            self.assertEqual(permissions(callee),expected[operation])
            self.assertEqual(re.findall(r"(?m)^    uses: (.+)$",caller_job),[
                "heatwaveqc/Tyr-Development-Standards/.github/workflows/reusable-native-"+operation+".yml@"+PIN])
            self.assertEqual(re.findall(r"(?m)^      tooling_sha: '([^']+)'$",caller_job),[PIN])
            self.assertEqual(callee.count("persist-credentials: false"),2)
            self.assertEqual(callee.count("actions/checkout@11d5960a326750d5838078e36cf38b85af677262"),2)
            self.assertEqual(callee.count("repository: heatwaveqc/Tyr-Development-Standards"),1)
            self.assertIn("--operation "+operation,callee)
        self.assertEqual(set(jobs(caller)),set(expected))
        for operation in consumer.OPERATIONS:
            with self.subTest(operation=operation):
                block=jobs(caller)[operation]
                reusable=(ROOT/(".github/workflows/reusable-native-"+operation+".yml")).read_text()
                check(operation,block,reusable)
                with self.assertRaises(AssertionError):
                    check(operation,block,reusable.replace("actions: read","actions: write",1))
                with self.assertRaises(AssertionError):
                    check(operation,block.replace(PIN,"2"*40,1),reusable)
                wrong=next(op for op in consumer.OPERATIONS if op!=operation)
                with self.assertRaises(AssertionError):
                    check(operation,block.replace("reusable-native-"+operation+".yml","reusable-native-"+wrong+".yml"),reusable)

class CommittedStartupTests(unittest.TestCase):
    def test_verified_local_inputs_and_exact_tooling_checkout(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            local,tooling=root/"local",root/"tooling"
            local.mkdir()
            tooling.mkdir()
            def commit(repo):
                def git(*args):
                    return subprocess.check_output(["git","-C",str(repo),*args],
                                                   stderr=subprocess.DEVNULL).decode().strip()
                git("init")
                git("add",".")
                git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-m","fixture")
                return git("rev-parse","HEAD")
            (tooling/"fixture").write_text("immutable reviewed source")
            pin=commit(tooling)
            f,cfg,policy,env,event=setup()
            cfg.update(mode="shadow",tooling_sha=pin)
            text=settings()
            files=provision.render(cfg,policy,{"#12":[]},text,{"module-ci.yml":"Module CI"},pin)
            files["docs/repository-settings.md"]=text
            for name,content in files.items():
                p=local/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(content,newline="\n")
            env["GITHUB_SHA"]=commit(local)
            raw,loaded,profile,effective,qa,md=consumer.local_inputs(local,tooling,pin,env)
            self.assertEqual(profile.repository,REPO)
            self.assertEqual(raw["tooling_sha"],pin)
            self.assertEqual(loaded,policy)
            self.assertEqual(qa,{"#12":[]})
            self.assertIs(effective["baseline"]["merge_setting_receipt"]["value"],True)
            with self.assertRaises(ValueError):
                consumer.local_inputs(local,tooling,"2"*40,env)
            (local/".github/integration-qa.json").write_text("{}")
            with self.assertRaises(ValueError):
                consumer.local_inputs(local,tooling,pin,env)

class PreToolingGuardTests(unittest.TestCase):
    def test_guard_checks_committed_pin_before_executable_checkout(self):
        import os
        import subprocess
        import tempfile
        guards=[]
        for operation in consumer.OPERATIONS:
            text=(ROOT/(".github/workflows/reusable-native-"+operation+".yml")).read_text()
            guards.extend(text.split("          python3 - <<'PY'\n")[1:])
        self.assertEqual(len(guards),3)
        scripts=["\n".join(line[10:] for line in g.split("          PY\n",1)[0].splitlines())
                 for g in guards]
        self.assertEqual(scripts,[scripts[0]]*3)
        self.assertNotIn("$"+"{{",scripts[0],"GitHub evaluates expressions even inside quoted heredoc source")
        f,cfg,policy,env,event=setup()
        cfg["mode"]="shadow"
        files=provision.render(cfg,policy,{},settings(),{"module-ci.yml":"Module CI"},PIN)
        with tempfile.TemporaryDirectory() as d:
            local=Path(d)/"local"
            local.mkdir()
            for name,content in files.items():
                p=local/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(content,newline="\n")
            def git(*args):
                return subprocess.check_output(["git","-C",str(local),*args],stderr=subprocess.DEVNULL).decode().strip()
            git("init")
            git("add",".")
            git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-m","fixture")
            runenv=dict(os.environ,**env,TOOLING_SHA=PIN)
            runenv["GITHUB_SHA"]=git("rev-parse","HEAD")
            def guard(**changes):
                return subprocess.run([sys.executable,"-c",scripts[0]],cwd=d,
                                      env=dict(runenv,**changes),capture_output=True).returncode
            self.assertEqual(guard(),0)
            self.assertNotEqual(guard(TOOLING_SHA="main"),0)
            self.assertNotEqual(guard(TOOLING_SHA="2"*40),0)
            self.assertNotEqual(guard(GITHUB_REPOSITORY="heatwaveqc/Down-In-Hell"),0)
            self.assertNotEqual(guard(GITHUB_REF="refs/pull/7/merge"),0)
            (local/provision.CALLER).write_text(files[provision.CALLER]+"# dirty\n")
            self.assertNotEqual(guard(),0)
            def committed_guard(caller):
                (local/provision.CALLER).write_text(caller,newline="\n")
                git("add",".")
                git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-m","caller mutation")
                runenv["GITHUB_SHA"]=git("rev-parse","HEAD")
                return guard()
            original=files[provision.CALLER]
            self.assertNotEqual(committed_guard(original.replace("reusable-native-observe.yml","reusable-native-execute.yml",1)),0)
            self.assertNotEqual(committed_guard(original.replace("reusable-native-revoke.yml@"+PIN,"reusable-native-revoke.yml@"+"2"*40,1)),0)
            self.assertNotEqual(committed_guard(original.replace("tooling_sha: '"+PIN+"'","tooling_sha: '"+("2"*40)+"'",1)),0)
            self.assertEqual(committed_guard(original),0)

    def test_control_path_and_bounded_hold_diagnostics(self):
        f,cfg,policy,env,event=setup()
        cfg["allowed_paths"]=["docs/repository-settings.md"]
        policy["ordinary_policy"]["main"]["paths"]=cfg["allowed_paths"]
        p=profiles.load(cfg,policy,env)
        with self.assertRaises(ValueError):
            clean.validate_config(cfg,policy,profile=p)
        self.assertEqual(clean.consumer_reason("clean baseline advance requires refresh/review"),"stale")
        self.assertEqual(clean.consumer_reason("missing or invalid authenticated control authorization"),"authorization")
        out=clean.bounded_output({"state":"idle","results":[{"state":"blocked","pr":9,
                       "reason_code":"stale","reason":"clean baseline advance requires refresh/review"},
                      {"state":"blocked","pr":10,"reason_code":"raw sensitive failure"}]},70,1,profile=p)
        self.assertEqual(out["results"][0]["reason_code"],"stale")
        self.assertNotIn("reason_code",out["results"][1])

if __name__=="__main__":
    unittest.main()

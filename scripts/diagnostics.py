import os
import platform
import shutil
import subprocess
import json
import argparse
import urllib.request
import urllib.error
from datetime import datetime,timezone
from pathlib import Path
import time

results=[]


def add_result(category,check,status,details):
    results.append({
        "category":category,
        "check":check,
        "status":status,
        "details":details
    })
def run_command(args,timeout=10):
    if not shutil.which(args[0]):
        return {
            "ok":False,
            "returncode":None,
            "stdout":"",
            "stderr":"Command not installed"
        }

    try:
        result=subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False
        )

        return {
            "ok":result.returncode==0,
            "returncode":result.returncode,
            "stdout":result.stdout.strip(),
            "stderr":result.stderr.strip()
        }

    except (OSError,subprocess.TimeoutExpired) as error:
        return {
            "ok":False,
            "returncode":None,
            "stdout":"",
            "stderr":str(error)
        }
def read_meminfo():
    memory={}

    for line in Path("/proc/meminfo").read_text().splitlines():
        key,value=line.split(":",1)
        memory[key]=int(value.strip().split()[0])

    return memory
def collect_system():
    #operating system and kernel
    add_result("system","environment","PASS",{
        "hostname":platform.node(),
        "os":platform.freedesktop_os_release().get("PRETTY_NAME","Unknown"),
        "architecture":platform.machine(),
        "kernel":platform.release(),
        "python":platform.python_version()
    })

    #system uptime
    uptime=float(Path("/proc/uptime").read_text().split()[0])

    add_result("system","uptime","PASS",{
        "uptime_seconds":round(uptime,2),
        "uptime_hours":round(uptime/3600,2)
    })

    #cpu load
    cpus=os.cpu_count() or 1
    load1,load5,load15=os.getloadavg()
    normalized_load=load1/cpus

    status="FAIL" if normalized_load>1.5 else "WARN" if normalized_load>=0.8 else "PASS"

    add_result("system","cpu_load",status,{
        "logical_cpus":cpus,
        "load_1m":load1,
        "load_5m":load5,
        "load_15m":load15,
        "normalized_load":round(normalized_load,3)
    })

    #memory availability
    memory=read_meminfo()
    total=memory["MemTotal"]
    available=memory["MemAvailable"]
    available_pct=available/total*100

    status="FAIL" if available_pct<10 else "WARN" if available_pct<20 else "PASS"

    add_result("system","available_memory",status,{
        "total_mib":round(total/1024,2),
        "available_mib":round(available/1024,2),
        "available_pct":round(available_pct,2)
    })

    #swap usage
    swap_total=memory.get("SwapTotal",0)
    swap_used=swap_total-memory.get("SwapFree",0)
    swap_pct=swap_used/swap_total*100 if swap_total else 0

    add_result("system","swap_usage","WARN" if swap_pct>=50 else "PASS",{
        "total_mib":round(swap_total/1024,2),
        "used_mib":round(swap_used/1024,2),
        "used_pct":round(swap_pct,2)
    })

    #root filesystem utilization
    disk=shutil.disk_usage("/")
    disk_pct=disk.used/disk.total*100

    status="FAIL" if disk_pct>=90 else "WARN" if disk_pct>=80 else "PASS"

    add_result("system","disk_usage",status,{
        "mountpoint":"/",
        "total_gib":round(disk.total/1024**3,2),
        "used_gib":round(disk.used/1024**3,2),
        "free_gib":round(disk.free/1024**3,2),
        "used_pct":round(disk_pct,2)
    })
def collect_network():
    checks={
        "interfaces":["ip","-br","addr"],
        "routing":["ip","route"],
        "listening_ports":["ss","-ltn"]
    }

    for check,args in checks.items():
        result=run_command(args)

        status="PASS" if result["ok"] else "SKIP" if result["stderr"]=="Command not installed" else "WARN"

        add_result("network",check,status,{
            "command":" ".join(args),
            "returncode":result["returncode"],
            "output":result["stdout"],
            "error":result["stderr"]
        })
def collect_application(health_url):
    start=time.perf_counter()

    details={
        "url":health_url,
        "http_status":None,
        "response_ms":None
    }

    try:
        with urllib.request.urlopen(health_url,timeout=5) as response:
            details["http_status"]=response.status
            body=response.read(65536)
            details["response_ms"]=round((time.perf_counter()-start)*1000,3)

        payload=json.loads(body)

        if not isinstance(payload,dict):
            raise ValueError("Expected a JSON object")

        details["application_status"]=payload.get("status")
        details["model_loaded"]=payload.get("model_loaded")
        details["model_version"]=payload.get("model_version")

        healthy=(
            details["http_status"]==200
            and details["application_status"]=="healthy"
            and details["model_loaded"] is True
        )

        add_result("application","health","PASS" if healthy else "FAIL",details)

    except urllib.error.HTTPError as error:
        details["http_status"]=error.code
        details["error"]=str(error)
        details["response_ms"]=round((time.perf_counter()-start)*1000,3)

        add_result("application","health","FAIL",details)

    except (OSError,ValueError) as error:
        details["error"]=str(error)
        details["response_ms"]=round((time.perf_counter()-start)*1000,3)

        add_result("application","health","FAIL",details)

def check_service(category,service):
    result=run_command(["systemctl","is-active",service])
    state=result["stdout"]

    if state=="active":
        status="PASS"
    elif state in ("inactive","failed","activating","deactivating"):
        status="FAIL"
    else:
        status="SKIP"

    add_result(category,f"{service}_service",status,{
        "state":state,
        "returncode":result["returncode"],
        "error":result["stderr"]
    })

    return state=="active"

def collect_docker():
    active=check_service("docker","docker")
    check_service("docker","containerd")

    if not active:
        add_result("docker","container_state","SKIP",{
            "reason":"Docker Engine is not active"
        })
        return

    result=run_command([
        "docker","inspect",
        "--format","{{json .State}}",
        "ai-inference"
    ])

    if not result["ok"]:
        add_result("docker","container_state","FAIL",{
            "error":result["stderr"]
        })
        return

    state=json.loads(result["stdout"])
    health=state.get("Health",{}).get("Status","not_configured")

    healthy=(
        state.get("Running") is True
        and health=="healthy"
        and not state.get("OOMKilled",False)
    )

    add_result("docker","container_state","PASS" if healthy else "FAIL",{
        "running":state.get("Running"),
        "health":health,
        "oom_killed":state.get("OOMKilled"),
        "exit_code":state.get("ExitCode")
    })

    stats=run_command([
        "docker","stats","--no-stream",
        "--format","{{json .}}",
        "ai-inference"
    ])

    add_result("docker","resource_usage","PASS" if stats["ok"] else "WARN",{
        "output":stats["stdout"],
        "error":stats["stderr"]
    })

def kubectl(args):
    return run_command(["k3s","kubectl"]+args)

def collect_kubernetes():
    active=check_service("kubernetes","k3s")

    if not active:
        add_result("kubernetes","cluster_checks","SKIP",{
            "reason":"K3s service is not active"
        })
        return

    #api server readiness
    result=kubectl(["get","--raw=/readyz"])

    ready=result["ok"] and result["stdout"]=="ok"

    add_result("kubernetes","api_readiness","PASS" if ready else "FAIL",{
        "response":result["stdout"],
        "error":result["stderr"]
    })

    #node readiness
    result=kubectl(["get","nodes","-o","json"])

    if result["ok"]:
        nodes=[]

        for node in json.loads(result["stdout"])["items"]:
            conditions={
                c["type"]:c["status"]
                for c in node["status"]["conditions"]
            }

            nodes.append({
                "name":node["metadata"]["name"],
                "ready":conditions.get("Ready"),
                "memory_pressure":conditions.get("MemoryPressure"),
                "disk_pressure":conditions.get("DiskPressure"),
                "pid_pressure":conditions.get("PIDPressure")
            })

        ready=bool(nodes) and all(n["ready"]=="True" for n in nodes)

        pressure=any(
            n[key]=="True"
            for n in nodes
            for key in ("memory_pressure","disk_pressure","pid_pressure")
        )

        status="FAIL" if not ready else "WARN" if pressure else "PASS"

        add_result("kubernetes","node_health",status,{"nodes":nodes})

    else:
        add_result("kubernetes","node_health","FAIL",{
            "error":result["stderr"]
        })

    #deployment readiness
    result=kubectl([
        "get","deployment","ai-inference",
        "-n","default","-o","json"
    ])

    if result["ok"]:
        deployment=json.loads(result["stdout"])
        desired=deployment["spec"].get("replicas",1)
        state=deployment["status"]

        ready=state.get("readyReplicas",0)
        available=state.get("availableReplicas",0)
        updated=state.get("updatedReplicas",0)

        reconciled=(
            state.get("observedGeneration",0)
            >=deployment["metadata"]["generation"]
        )

        healthy=(
            desired>0
            and ready==desired
            and available==desired
            and updated==desired
            and reconciled
        )

        add_result("kubernetes","deployment_readiness","PASS" if healthy else "FAIL",{
            "desired":desired,
            "ready":ready,
            "available":available,
            "updated":updated,
            "generation_reconciled":reconciled
        })

    else:
        add_result("kubernetes","deployment_readiness","FAIL",{
            "error":result["stderr"]
        })
    #individual inference pods
    result=kubectl([
        "get","pods","-n","default",
        "-l","app=ai-inference","-o","json"
    ])

    if result["ok"]:
        pods=[]

        for pod in json.loads(result["stdout"])["items"]:
            state=pod["status"]
            containers=state.get("containerStatuses",[])

            ready=any(
                c["type"]=="Ready" and c["status"]=="True"
                for c in state.get("conditions",[])
            )

            pods.append({
                "name":pod["metadata"]["name"],
                "phase":state.get("phase"),
                "ready":ready,
                "restarts":sum(c.get("restartCount",0) for c in containers),
                "terminating":bool(pod["metadata"].get("deletionTimestamp"))
            })

        active_pods=[p for p in pods if not p["terminating"]]

        healthy=bool(active_pods) and all(
            p["phase"]=="Running" and p["ready"]
            for p in active_pods
        )

        restarted=any(p["restarts"]>0 for p in active_pods)

        status="FAIL" if not healthy else "WARN" if restarted else "PASS"

        add_result("kubernetes","pod_health",status,{"pods":pods})

    else:
        add_result("kubernetes","pod_health","FAIL",{
            "error":result["stderr"]
        })

    #recent warning events
    result=kubectl([
        "get","events","-n","default",
        "--field-selector=type=Warning",
        "--sort-by=.metadata.creationTimestamp",
        "-o","json"
    ])

    if result["ok"]:
        events=json.loads(result["stdout"])["items"]

        warnings=[
            {
                "reason":event.get("reason"),
                "object":event.get("involvedObject",{}).get("name"),
                "count":event.get("count",1),
                "last_seen":event.get("lastTimestamp")
            }
            for event in events[-10:]
        ]

        add_result("kubernetes","warning_events","WARN" if warnings else "PASS",{
            "total_warning_records":len(events),
            "recent_warnings":warnings
        })

    else:
        add_result("kubernetes","warning_events","WARN",{
            "error":result["stderr"]
        })
def safe_collect(category,collector,*args):
    try:
        collector(*args)

    except Exception as error:
        add_result(category,"collector_error","FAIL",{
            "error_type":type(error).__name__,
            "error":str(error)
        })
def build_summary():
    summary={
        "PASS":0,
        "WARN":0,
        "FAIL":0,
        "SKIP":0
    }

    for result in results:
        summary[result["status"]]+=1

    if summary["FAIL"]>0:
        overall="FAIL"
        exit_code=2

    elif summary["WARN"]>0 or any(
        r["status"]=="SKIP"
        and r["check"]!="mode_selection"
        for r in results
    ):
        overall="WARN"
        exit_code=1

    else:
        overall="PASS"
        exit_code=0

    return summary,overall,exit_code

def print_report(report):
    print("="*65)
    print("AI INFRASTRUCTURE DIAGNOSTICS LAB")
    print("="*65)

    print(f"Timestamp : {report['timestamp']}")
    print(f"Hostname  : {report['hostname']}")
    print(f"Mode      : {report['mode']}")
    print(f"Duration  : {report['duration_seconds']} seconds")

    for result in report["results"]:
        print()
        print(
            f"[{result['status']}] "
            f"{result['category'].upper()} / "
            f"{result['check']}"
        )

        for key,value in result["details"].items():
            if isinstance(value,(dict,list)):
                value=json.dumps(value)

            print(f"  {key}: {value}")

    print()
    print("="*65)
    print("DIAGNOSTIC SUMMARY")
    print("="*65)

    for status,count in report["summary"].items():
        print(f"{status:<6}: {count}")

    print(f"TOTAL : {len(report['results'])}")
    print(f"OVERALL: {report['overall']}")
    print("="*65)

def main():
    parser=argparse.ArgumentParser(
        description="AI Infrastructure Diagnostic Utility"
    )

    parser.add_argument(
        "--mode",
        choices=["native","docker","kubernetes"],
        required=True,
        help="Infrastructure deployment environment"
    )

    parser.add_argument(
        "--health-url",
        default=None,
        help="Application health endpoint"
    )

    parser.add_argument(
        "--json-output",
        default=None,
        help="Optional JSON report output path"
    )

    args=parser.parse_args()

    results.clear()
    start=time.perf_counter()

    health_url=args.health_url

    if health_url is None:
        if args.mode=="kubernetes":
            result=kubectl([
                "get","svc","ai-inference",
                "-n","default",
                "-o","jsonpath={.spec.clusterIP}"
            ])

            if result["ok"] and result["stdout"] not in ("","None"):
                health_url=f"http://{result['stdout']}:8000/health"

        else:
            health_url="http://127.0.0.1:8000/health"

    safe_collect("system",collect_system)
    safe_collect("network",collect_network)

    if health_url:
        safe_collect("application",collect_application,health_url)

    else:
        add_result("application","health","FAIL",{
            "error":"Unable to determine application health endpoint"
        })

    if args.mode=="docker":
        safe_collect("docker",collect_docker)

    else:
        add_result("docker","mode_selection","SKIP",{
            "reason":f"Selected mode: {args.mode}"
        })

    if args.mode=="kubernetes":
        safe_collect("kubernetes",collect_kubernetes)

    else:
        add_result("kubernetes","mode_selection","SKIP",{
            "reason":f"Selected mode: {args.mode}"
        })

    summary,overall,exit_code=build_summary()

    report={
        "timestamp":datetime.now(timezone.utc).isoformat(),
        "hostname":platform.node(),
        "mode":args.mode,
        "duration_seconds":round(time.perf_counter()-start,3),
        "overall":overall,
        "summary":summary,
        "results":results
    }

    print_report(report)

    if args.json_output:
        try:
            output=Path(args.json_output)

            with output.open("x") as file:
                json.dump(report,file,indent=2)

            print(f"JSON report saved: {output}")

        except OSError as error:
            print(f"Report export failed: {error}")
            return 2

    return exit_code


if __name__=="__main__":
    raise SystemExit(main())

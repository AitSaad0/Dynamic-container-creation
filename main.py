from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import docker
import threading
import time



app = FastAPI(title="Docker Manager")
client = docker.from_env()

class RunRequest(BaseModel):
    image: str = "alpine"
    command: str = "echo Hello, World!"
    name: str | None = None
    timeout: int | None = None 
    mem_limits: str = "128m"
    cpu_quota: int = 50_000  
    cpu_period: int = 100_000


def kill_after(container_id: str, delay: int):
    time.sleep(delay)
    try: 
        container = client.containers.get(container_id)
        if container.status in ("running", "created"):
            container.kill()
            container.remove()
            print(f"[timeout] container {container_id} killed after {delay}s")
    except docker.errors.NotFound: 
        pass


@app.post("/run")
def run_container(req: RunRequest): 
    try:
        container = client.containers.run(
            image=req.image, 
            command=req.command, 
            name=req.name,
            detach=True,
            auto_remove=False,
            mem_limit=req.mem_limit, 
            memswap_limit=req.mem_limit, 
            cpu_quota=req.cpu_quota,
            cpu_period=req.cpu_period,
            network_mode="none",         
            read_only=True,                    
            security_opt=["no-new-privileges"],
        )

        t = threading.Thread(
            target=kill_after,
            args=(container.id, req.timeout),
            daemon=True
        )
        t.start()

        
        return {
            "container_id": container.id,
            "name" : container.name,
            "status": container.status,
            "image" : req.image,
            "command": req.command,
             "limits": {
                "mem": req.mem_limit,
                "cpu_quota": req.cpu_quota,
                "timeout_sec": req.timeout,
            },
        }
    except docker.errors.ImageNotFound:
        raise HTTPException(404, f"Image '{req.image}' introuvable")
    except docker.errors.APIError as e:
        raise HTTPException(500, str(e))
    
@app.get("/containers")
def list_containers(all: bool = False):
    containers = client.containers.list(all=all)
    return [
        {
            "id": c.id,
            "name": c.name,
            "status": c.status,
            "image": c.image.tags[0] if c.image.tags else "untagged",
            "command": c.attrs['Config']['Cmd']
        }
        for c in containers
    ]

@app.get("/containers/{container_id}/logs")
def get_logs(container_id: str):
    try:
        container = client.containers.get(container_id)
        logs = container.logs().decode("utf-8")
        return {"id": container_id, "logs": logs}
    except docker.errors.NotFound:
        raise HTTPException(404, f"Container '{container_id}' introuvable")


@app.delete("/stop/{container_id}")
def stop_container(container_id: str):
    try:
        container = client.containers.get(container_id)
        container.stop()
        container.remove()
        return {"message": f"Container {container_id} stoppé et supprimé"}
    except docker.errors.NotFound:
        raise HTTPException(404, f"Container '{container_id}' introuvable")


@app.delete("/cleanup")
def cleanup():
    """Supprime tous les containers stoppés/exited."""
    removed = []
    for c in client.containers.list(all=True):
        if c.status in ("exited", "dead"):
            removed.append(c.short_id)
            c.remove(force=True)
    return {"removed": removed, "count": len(removed)}


@app.get("/health")
def health():
    """Healthcheck — vérifie que le daemon Docker est joignable."""
    try:
        info = client.info()
        return {
            "status": "ok",
            "docker_version": info["ServerVersion"],
            "containers_running": info["ContainersRunning"],
            "containers_total": info["Containers"],
        }
    except Exception as e:
        raise HTTPException(503, f"Docker daemon unreachable: {e}")
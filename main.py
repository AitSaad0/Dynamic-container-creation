from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import docker


app = FastAPI(title="Docker Manager")
client = docker.from_env()

class RunRequest(BaseModel):
    image: str = "alpine"
    command: str = "echo Hello, World!"
    name: str | None = None

@app.post("/run")
def run_container(req: RunRequest): 
    try:
        container = client.containers.run(
            image=req.image, 
            command=req.command, 
            name=req.name,
            detach=True,
            auto_remove=False
        )
        return {
            "container_id": container.id,
            "name" : container.name,
            "status": container.status,
            "image" : req.image,
            "command": req.command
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

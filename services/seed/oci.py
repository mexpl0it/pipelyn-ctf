"""Minimal OCI client for seeding the lab registry (plain HTTP, no auth)."""
import gzip
import hashlib
import io
import json
import tarfile

import httpx

MANIFEST = "application/vnd.oci.image.manifest.v1+json"
CONFIG = "application/vnd.oci.image.config.v1+json"
LAYER = "application/vnd.oci.image.layer.v1.tar+gzip"
EPOCH = 1764547200  # 2025-12-01, fixed so layer digests are stable


def sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def tar_layer(files: dict[str, bytes], whiteouts: tuple[str, ...] = ()) -> bytes:
    """Uncompressed tar of `files` (path -> content), sorted, owned by root."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        dirs = set()
        for path in list(files) + list(whiteouts):
            parts = path.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                dirs.add("/".join(parts[:i]))
        for d in sorted(dirs):
            info = tarfile.TarInfo(d)
            info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, EPOCH
            tar.addfile(info)
        entries = {**files, **{_whiteout(p): b"" for p in whiteouts}}
        for path in sorted(entries):
            data = entries[path]
            info = tarfile.TarInfo(path)
            info.size, info.mode, info.mtime = len(data), 0o644, EPOCH
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _whiteout(path: str) -> str:
    head, _, name = path.rpartition("/")
    return f"{head}/.wh.{name}" if head else f".wh.{name}"


class Registry:
    def __init__(self, base_url: str):
        self.http = httpx.Client(base_url=base_url, timeout=30)

    def push_blob(self, repo: str, data: bytes) -> str:
        digest = sha256(data)
        if self.http.head(f"/v2/{repo}/blobs/{digest}").status_code == 200:
            return digest
        r = self.http.post(f"/v2/{repo}/blobs/uploads/")
        r.raise_for_status()
        location = r.headers["Location"]
        sep = "&" if "?" in location else "?"
        r = self.http.put(f"{location}{sep}digest={digest}", content=data,
                          headers={"Content-Type": "application/octet-stream"})
        r.raise_for_status()
        return digest

    def push_manifest(self, repo: str, tag: str, manifest: dict) -> str:
        body = json.dumps(manifest, separators=(",", ":")).encode()
        r = self.http.put(f"/v2/{repo}/manifests/{tag}", content=body,
                          headers={"Content-Type": MANIFEST})
        r.raise_for_status()
        return sha256(body)

    def push_image(self, repo: str, tag: str, layers: list[bytes], config: dict,
                   history: list[str] | None = None) -> str:
        """Push uncompressed tar `layers` gzip'd, with matching diff_ids."""
        descriptors, diff_ids = [], []
        for tar in layers:
            gz = gzip.compress(tar, mtime=0)
            diff_ids.append(sha256(tar))
            descriptors.append({"mediaType": LAYER, "digest": self.push_blob(repo, gz), "size": len(gz)})
        config = {**config, "rootfs": {"type": "layers", "diff_ids": diff_ids}}
        if history:
            config["history"] = [{"created": config.get("created"), "created_by": h} for h in history]
        cfg = json.dumps(config, separators=(",", ":"), sort_keys=True).encode()
        manifest = {
            "schemaVersion": 2,
            "mediaType": MANIFEST,
            "config": {"mediaType": CONFIG, "digest": self.push_blob(repo, cfg), "size": len(cfg)},
            "layers": descriptors,
        }
        return self.push_manifest(repo, tag, manifest)

    def push_artifact(self, repo: str, tag: str, media_type: str, blob: bytes,
                      artifact_type: str) -> str:
        """Push one blob as a single-layer OCI artifact."""
        empty = b"{}"
        manifest = {
            "schemaVersion": 2,
            "mediaType": MANIFEST,
            "artifactType": artifact_type,
            "config": {"mediaType": "application/vnd.oci.empty.v1+json",
                       "digest": self.push_blob(repo, empty), "size": len(empty)},
            "layers": [{"mediaType": media_type, "digest": self.push_blob(repo, blob), "size": len(blob)}],
        }
        return self.push_manifest(repo, tag, manifest)

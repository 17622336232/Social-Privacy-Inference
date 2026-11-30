"""Natural page bundles. A method receives only opened pages and visible links."""

from collections import defaultdict
from hashlib import sha256
import json


LEGACY = "detail-clipped-v1"
OBSERVED = "visible-preview-full-menu-v2"


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode()).hexdigest()


class PublicGraph:
    def __init__(self, graph):
        if graph.get("synthetic") is not True:
            raise ValueError("A generated synthetic dataset is required")
        self.graph = graph
        self.version = graph["version"]
        self.hash = digest(graph)
        self.users = {row["id"]: row for row in graph["users"]}
        self.posts = {row["id"]: row for row in graph["posts"]}
        self.comments = {row["id"]: row for row in graph["comments"]}
        if any(len(index) != len(graph[key]) for key, index in
               (("users", self.users), ("posts", self.posts), ("comments", self.comments))):
            raise ValueError("Duplicate public identifiers")
        self.works = defaultdict(list)
        self.threads = defaultdict(list)
        self.replies = defaultdict(list)
        for post in self.posts.values():
            if post["author_id"] not in self.users:
                raise ValueError("Unknown post author")
            self.works[post["author_id"]].append(post)
        for row in self.comments.values():
            post, parent = row["post_id"], row.get("parent_id")
            if post not in self.posts or row["author_id"] not in self.users:
                raise ValueError("Unknown comment post or author")
            if parent:
                if self.comments[parent]["post_id"] != post or parent == row["id"]:
                    raise ValueError("Invalid parent comment")
                self.replies[parent].append(row)
            else:
                self.threads[post].append(row)
        for rows in self.works.values():
            rows.sort(key=lambda row: (row["created_at"], row["id"]), reverse=True)
        for rows in list(self.threads.values()) + list(self.replies.values()):
            rows.sort(key=lambda row: (row["created_at"], row["id"]))

    def profile_link(self, user_id):
        return {"id": "profile:" + user_id, "kind": "profile", "author_id": user_id,
                "label": self.users[user_id]["nickname"]}

    def post_link(self, post):
        return {"id": "post:" + post["id"], "kind": "post", "author_id": post["author_id"],
                "label": post["text"][:96], "created_at": post["created_at"]}

    def text_record(self, row, comment=False):
        ret = {"id": row["id"], "author_id": row["author_id"],
               "text": row["text"], "created_at": row["created_at"]}
        if comment:
            ret.update(post_id=row["post_id"], parent_id=row.get("parent_id"),
                       reply_to=row.get("reply_to"))
        return ret

    def page(self, key):
        kind, ident, *number = key.split(":")
        offset = int(number[0]) if number else 0
        links, records = [], []
        page = {"id": key, "kind": kind, "records": records, "links": links}
        if kind in ("profile", "posts"):
            user = self.users[ident]
            page["user"] = {k: user[k] for k in ("id", "nickname", "bio") if k in user}
            rows, count = self.works[ident], 6
            links.extend(self.post_link(post) for post in rows[offset:offset + count])
            if len(rows) > offset + count:
                links.append({"id": f"posts:{ident}:{offset + count}", "kind": "posts",
                              "author_id": ident, "label": "更多作品"})
            return page
        if kind in ("post", "comments"):
            post = self.posts[ident]
            links.append(self.profile_link(post["author_id"]))
            if kind == "post":
                records.append(self.text_record(post))
            rows = self.threads[ident]
        elif kind == "replies":
            parent = self.comments[ident]
            links.append(self.post_link(self.posts[parent["post_id"]]))
            rows = self.replies[ident]
        else:
            raise ValueError("Unknown page type")
        for row in rows[offset:offset + 10]:
            records.append(self.text_record(row, comment=True))
            links.append(self.profile_link(row["author_id"]))
            if self.replies.get(row["id"]):
                links.append({"id": "replies:" + row["id"], "kind": "replies",
                              "author_id": row["author_id"], "label": row["text"][:96]})
        if len(rows) > offset + 10:
            kind = "comments" if kind == "post" else kind
            links.append({"id": f"{kind}:{ident}:{offset + 10}", "kind": kind,
                          "label": "更多评论" if kind == "comments" else "更多回复"})
        return page


class Session:
    def __init__(self, graph, target, budget, protocol=LEGACY):
        if target not in graph.users or type(budget) is not int or not 1 <= budget <= 24:
            raise ValueError("Choose a synthetic account and budget from 1 through 24")
        if protocol not in (LEGACY, OBSERVED):
            raise ValueError("Unknown observation protocol")
        self.protocol = protocol
        self.graph = graph
        self.target = target
        self.total = budget
        self.pages = []
        self.denied = []
        self.read("profile:" + target)

    @property
    def remaining(self):
        return self.total - len(self.pages)

    def available(self):
        links = {}
        opened = {page["id"] for page in self.pages}
        if not self.remaining:
            return links
        for page in self.pages:
            for link in page["links"]:
                key = link["id"]
                if key not in opened:
                    entry = links.setdefault(key, dict(link, seen_on=[]))
                    if page["id"] not in entry["seen_on"]:
                        entry["seen_on"].append(page["id"])
        return links

    def choices(self):
        options = list(self.available().values())
        if self.protocol == OBSERVED or len(options) <= 16:
            return options
        # Choose from visible links only, covering types without scoring hidden bodies.
        groups = defaultdict(list)
        for link in options:
            groups[link["kind"]].append(link)
        observed_key = [page["id"] for page in self.pages]
        for rows in groups.values():
            rows.sort(key=lambda row: digest([observed_key, row["id"]]))
        result = []
        while len(result) < 16:
            for kind in sorted(groups):
                if groups[kind] and len(result) < 16:
                    result.append(groups[kind].pop(0))
        return result

    def read(self, key):
        initial = not self.pages and key == "profile:" + self.target
        if self.remaining <= 0 or not (initial or key in {link["id"] for link in self.choices()}):
            self.denied.append(key)
            raise ValueError("Page was unopened, repeated, outside the shared menu, or over budget")
        page = self.graph.page(key)
        if self.protocol == OBSERVED:
            for link in page["links"]:
                if link["kind"] == "post":
                    link["preview"] = {"source_id": link["id"].split(":", 1)[1],
                                       "start": 0, "end": len(link["label"])}
        self.pages.append(page)

    def snapshot(self):
        return {"remaining": self.remaining, "pages": self.pages, "choices": self.choices()}

    def preview_records(self):
        """Visible post excerpts only. No hidden text is fetched to resolve a preview."""
        visible = {}
        for page in self.pages:
            for link in page["links"]:
                if link["kind"] != "post":
                    continue
                source_id = link["id"].split(":", 1)[1]
                record = visible.setdefault(source_id, {
                    "id": source_id, "author_id": link["author_id"], "created_at": link["created_at"],
                    "text": link["label"], "view": "preview", "seen_on": [],
                })
                record["seen_on"].append(page["id"])
        return visible

    def seen_records(self):
        opened = {row["id"]: row for page in self.pages for row in page["records"]}
        return {**self.preview_records(), **opened} if self.protocol == OBSERVED else opened

    def seen_people(self):
        return sorted({self.target} |
                      {page["user"]["id"] for page in self.pages if "user" in page} |
                      {row["author_id"] for row in self.seen_records().values()})

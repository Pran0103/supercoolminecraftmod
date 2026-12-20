import os, re, json, sys
B = "build/VanillaVehicles"
fns = {}
for root, _, files in os.walk(B):
    for f in files:
        p = os.path.join(root, f); rel = os.path.relpath(p, B)
        if f.endswith(".json") or f == "pack.mcmeta":
            json.load(open(p))
        if f.endswith(".mcfunction"):
            m = re.match(r"(?:(kb)/)?data/(\w+)/function/(.+)\.mcfunction", rel)
            fns.setdefault(f"{m.group(2)}:{m.group(3)}", []).append((m.group(1), open(p).read().splitlines()))
errs = []
load = "\n".join(fns["jets:load"][0][1])
objs = set(re.findall(r"objectives add (\S+)", load))
objs |= {"vehicle"}
consts = set(re.findall(r"players set (#-?\d+) jets.tmp", load))
macro_fns = set()
for name, variants in fns.items():
    for ov, lines in variants:
        for i, l in enumerate(lines):
            where = f"{ov or 'base'}:{name}:{i+1}"
            if l.startswith("$"):
                macro_fns.add(name)
                if "$(" not in l: errs.append(f"{where} macro line without $(...)")
            elif "$(" in l: errs.append(f"{where} $( in non-macro line")
            for ref in re.findall(r"function (jets:[\w/]+)", l):
                if ref not in fns and "$(" not in l: errs.append(f"{where} missing function {ref}")
            for o in re.findall(r"(?:@s|#[\w-]+|@e\[[^\]]*\]) (jets\.\w+)", l):
                if o not in objs: errs.append(f"{where} undeclared objective {o}")
            for o in re.findall(r"scores=\{(\w+)=", l):
                if o not in objs: errs.append(f"{where} undeclared objective {o}")
            for c in re.findall(r"(#-?\d+) jets\.tmp", l):
                if c not in consts and name != "jets:load": errs.append(f"{where} constant {c} never set")
            if l.count("[") != l.count("]") or l.count("{") != l.count("}"):
                errs.append(f"{where} unbalanced brackets")
            if "tellraw" in l or "title" in l:
                js = l[l.index("tellraw")+8:] if "tellraw" in l else l[l.index("actionbar")+10:]
                js = js.split(" ", 1)[1] if js.startswith("@") else js
                try: json.loads(js)
                except Exception as e: errs.append(f"{where} bad text json: {e}")
# every macro function must be called with storage
for name, variants in fns.items():
    for ov, lines in variants:
        for i, l in enumerate(lines):
            for ref in re.findall(r"function (jets:[\w/$()]+)(.*)", l):
                tgt, rest = ref
                if tgt in macro_fns and "with storage" not in rest:
                    errs.append(f"{name}:{i+1} calls macro {tgt} without 'with storage'")
# macro args present in storage writers
print("functions:", len(fns), "macro functions:", sorted(macro_fns))
print("\n".join(errs) if errs else "NO ERRORS")

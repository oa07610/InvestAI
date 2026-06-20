import ast, os, sys

missing = []
for root, dirs, files in os.walk("app"):
    dirs[:] = [d for d in dirs if d != "__pycache__"]
    for f in files:
        if not f.endswith(".py"):
            continue
        path = os.path.join(root, f)
        with open(path) as fh:
            tree = ast.parse(fh.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("app."):
                mod_path = node.module.replace(".", "/") + ".py"
                pkg_path = node.module.replace(".", "/") + "/__init__.py"
                if not os.path.exists(mod_path) and not os.path.exists(pkg_path):
                    missing.append(f"{path}: import {node.module}")

if missing:
    print("BROKEN IMPORTS:")
    for m in missing:
        print(f"  {m}")
    sys.exit(1)
else:
    print("All internal imports resolve OK")

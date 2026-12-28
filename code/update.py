"""Optional update for a lab stack created with this checkout."""

import sys

sys.path.insert(0, ".")
import lab

c = lab.config()
if c["status"] not in ("UPDATE_COMPLETE", "CREATE_COMPLETE"):
    raise SystemExit("Not ready")
lab.cf.update_stack(
    StackName=c["id"], TemplateBody=lab.json.dumps(lab.build()), Capabilities=["CAPABILITY_IAM"]
)
lab.cf.get_waiter("stack_update_complete").wait(StackName=c["id"], WaiterConfig={"Delay": 5})
print(lab.config()["status"])


import sys
import yaml
import os
import requests
import argparse
import time
import random
import uuid

from collections import Counter
from validate import validate


# Part 6.1: Implement --dry-run
parser = argparse.ArgumentParser(
    description="Synchronise API configuration with desired intent"
)

parser.add_argument(
    "intent_file",
    help="Path to the YAML intent file"
)

parser.add_argument(
    "--dry-run",
    action="store_true",
    help="Print the change plan without applying changes"
)

args = parser.parse_args()

# Week 8: Validate intent against YANG before contacting API
ok, msg = validate(args.intent_file)

if not ok:
    print(f"INVALID: {args.intent_file}")
    print(msg)
    sys.exit(1)

print(f"VALID: {args.intent_file} matches wic2005-intent.yang")

# Part 1: Read YAML
#Read the YAML configuration file
with open(args.intent_file, "r") as file:
    config = yaml.safe_load(file)

#Extract the VLANs and ACLs from the configuration
vlans = config.get("vlans", [])
acl = config.get("acl", [])

# Apply the protocol default defined by the YANG model
for rule in acl:
    rule.setdefault("protocol", "any")

#Display the VLANs and ACLs
print("VLANs:")
for vlan in vlans:
    print(vlan)

print("\nACLs:")
for rule in acl:
    print(rule)

#To standardise ACL entries
def acl_key(acl):
    return (
        acl.get("action"),
        acl.get("src"),
        acl.get("dst"),
        acl.get("protocol", "any"),
        acl.get("port"),
        acl.get("description")
    )


# PART 2: Authentication and API Interaction

API = os.getenv("LAB_API_URL", "http://api:8000")

class Client:
    """A logged-in session with the lab API."""

    def __init__(self):
        self.token = None
        self.requests = 0  # how many HTTP requests this client sent, retries included

    
    def login(self):
        """Get a fresh authentication token with retries."""

        try:
            user = os.environ["LAB_USERNAME"]
            password = os.environ["LAB_PASSWORD"]

        except KeyError:
            sys.exit("Set LAB_USERNAME and LAB_PASSWORD in the environment first.")

        max_attempts = 6

        for attempt in range(max_attempts):

            self.requests += 1

            try:
                r = requests.post(
                    f"{API}/api/v1/auth/token",
                    json={
                        "username": user,
                        "password": password
                    },
                    timeout=5
                )

            except (requests.ConnectionError, requests.Timeout):

                if attempt == max_attempts - 1:
                    raise

                delay = (2 ** attempt) + random.random()
                time.sleep(delay)
                continue

            if r.status_code == 429:

                delay = float(r.headers.get("Retry-After", 1))
                print(f"Login rate limited. Waiting {delay}s")
                time.sleep(delay)
                continue

            if r.status_code == 503:

                delay = (2 ** attempt) + random.random()
                print(f"Login unavailable. Retrying in {delay:.2f}s")
                time.sleep(delay)
                continue

            r.raise_for_status()

            self.token = r.json()["token"]

            print(f"logged in as {user}")
            return

        raise RuntimeError("Maximum login attempts exceeded")


    # PART 3: Read current network configuration from the API

    def get_vlans(self):
        """GET the VLANs from the API."""

        return self.get_all(f"{API}/api/v1/vlans")

    def get_acls(self):
        """GET the ACLs from the API."""

        return self.get_all(f"{API}/api/v1/acl/entries")

    
    def request(self, method, url, data=None, idempotency_key=None):
        """Send an authenticated HTTP request with safe retries."""

        # Generate the key ONCE before the retry loop
        if method == "POST" and idempotency_key is None:
            idempotency_key = str(uuid.uuid4())

        max_attempts = 6

        for attempt in range(max_attempts):

            if self.token is None:
                self.login()

            headers = {
                "Authorization": f"Bearer {self.token}"
            }

            if idempotency_key is not None:
                headers["Idempotency-Key"] = idempotency_key

            self.requests += 1

            try:
                r = requests.request(
                    method,
                    url,
                    headers=headers,
                    json=data,
                    timeout=5
                )

            except (requests.ConnectionError, requests.Timeout):

                if attempt == max_attempts - 1:
                    raise

                delay = (2 ** attempt) + random.random()
                print(f"Connection error. Retrying in {delay:.2f}s")
                time.sleep(delay)
                continue

            # Handle expired token
            if r.status_code == 401:
                print("Token expired. Logging in again...")
                self.token = None
                continue

            # Handle rate limiting
            if r.status_code == 429:
                delay = float(r.headers.get("Retry-After", 1))
                print(f"Rate limited. Waiting {delay}s")
                time.sleep(delay)
                continue

            # Handle temporary server failure
            if r.status_code == 503:
                delay = (2 ** attempt) + random.random()
                print(f"Server unavailable. Retrying in {delay:.2f}s")
                time.sleep(delay)
                continue

            # A repeated DELETE may return 404
            if method == "DELETE" and r.status_code == 404:
                return r

            r.raise_for_status()
            return r

        raise RuntimeError(f"Maximum retry attempts exceeded: {method} {url}")

    
    def get_all(self, url):
        """Retrieve all items across multiple pages."""

        items = []

        while url is not None:

            r = self.request("GET", url)
            data = r.json()

            items.extend(data["items"])

            url = data.get("next")

        return {"items": items, "next": None}

    
    def put_vlan(self, vlan_id, name):
        """Create or update a VLAN."""

        return self.request(
            "PUT",
            f"{API}/api/v1/vlans/{vlan_id}",
            data={"name": name}
        )


    def delete_vlan(self, vlan_id):
        """Delete a VLAN."""

        if vlan_id == 1:
            raise ValueError("VLAN 1 cannot be deleted")

        return self.request(
            "DELETE",
            f"{API}/api/v1/vlans/{vlan_id}"
        )


    def create_acl(self, acl):
        """Create an ACL entry."""

        return self.request(
            "POST",
            f"{API}/api/v1/acl/entries",
            data=acl
        )


    def delete_acl(self, acl_id):
        """Delete an ACL entry."""

        return self.request(
            "DELETE",
            f"{API}/api/v1/acl/entries/{acl_id}"
        )






def apply_plan(client, plan):
    """Execute all planned configuration changes."""

    print("\n=== Applying Changes ===")

    for change in plan:

        action = change["action"]
        resource = change["resource"]

        if resource == "vlan":

            if action in ("create", "update"):

                r = client.put_vlan(
                    change["id"],
                    change["name"]
                )

                print(f"[{action.upper()}] VLAN {change['id']} - HTTP {r.status_code}")

            elif action == "delete":

                r = client.delete_vlan(change["id"])

                print(f"[DELETE] VLAN {change['id']} - HTTP {r.status_code}")

        elif resource == "acl":

            if action == "create":

                r = client.create_acl(change["data"])

                print(f"[CREATE] ACL {change['data']['description']} - HTTP {r.status_code}")

            elif action == "delete":

                r = client.delete_acl(change["id"])

                print(f"[DELETE] ACL {change['id']} - HTTP {r.status_code}")

    print("\nAll planned changes applied.")


# Verify function

def verify_config(client, vlans, acl_entries):
    """Verify that the API configuration matches the intent."""

    print("\n=== Verifying Configuration ===")

    # Retrieve the updated configuration
    actual_vlans = client.get_vlans()["items"]
    actual_acls = client.get_acls()["items"]

    # Compare VLANs, excluding protected VLAN 1
    desired_vlan_map = {
        vlan["id"]: vlan["name"]
        for vlan in vlans
    }

    actual_vlan_map = {
        vlan["id"]: vlan["name"]
        for vlan in actual_vlans
        if vlan["id"] != 1
    }

    vlan_match = desired_vlan_map == actual_vlan_map

    # Compare ACL rules, including duplicate counts
    desired_acl_counts = Counter(
        acl_key(acl) for acl in acl_entries
    )

    actual_acl_counts = Counter(
        acl_key(acl) for acl in actual_acls
    )

    acl_match = desired_acl_counts == actual_acl_counts

    # Display verification results
    if vlan_match:
        print("[PASS] VLAN configuration matches intent.")
    else:
        print("[FAIL] VLAN configuration does not match intent.")

    if acl_match:
        print("[PASS] ACL configuration matches intent.")
    else:
        print("[FAIL] ACL configuration does not match intent.")

    if vlan_match and acl_match:
        print("\nVerification successful!")
        return True

    print("\nVerification failed!")
    return False


# Create a Client object
client = Client()

# Log in
client.login()
print("Token received:", bool(client.token))

# Retrieve current configurations
current_vlans = client.get_vlans()
current_acls = client.get_acls()

# Display results
print("\n=== Current VLANs ===")
print(current_vlans)

print("\n=== Current ACL Entries ===")
print(current_acls)


# PART 4.1: Compare desired and current VLAN configurations
desired_by_id = {
    vlan["id"]: vlan["name"]
    for vlan in vlans
}

current_by_id = {
    vlan["id"]: vlan["name"]
    for vlan in current_vlans["items"]
}

print("\n=== Desired VLANs by ID ===")
print(desired_by_id)

print("\n=== Current VLANs by ID ===")
print(current_by_id)

plan = []

print("\n=== VLAN Change Plan ===")

for vlan_id, name in desired_by_id.items():

    if vlan_id not in current_by_id:
        print(f"[CREATE] VLAN {vlan_id}: {name}")

        plan.append({
            "action": "create",
            "resource": "vlan",
            "id": vlan_id,
            "name": name
        })

    elif current_by_id[vlan_id] != name:
        print(f"[UPDATE] VLAN {vlan_id}: {current_by_id[vlan_id]} -> {name}")

        plan.append({
            "action": "update",
            "resource": "vlan",
            "id": vlan_id,
            "name": name
        })

    else:
        print(f"[KEEP] VLAN {vlan_id}: {name}")


for vlan_id, name in current_by_id.items():

    if vlan_id == 1:
        print(f"[KEEP] VLAN {vlan_id}: {name} (protected)")
        continue

    if vlan_id not in desired_by_id:
        print(f"[DELETE] VLAN {vlan_id}: {name}")

        plan.append({
            "action": "delete",
            "resource": "vlan",
            "id": vlan_id
        })

# PART 4.2: Compare desired and current ACL configurations

desired_acl_by_key = {
    acl_key(acl): acl
    for acl in acl
}

current_acl_by_key = {
    acl_key(acl): acl
    for acl in current_acls["items"]
}



print("\n=== ACL Change Plan ===")

# Identify ACL entries to create or keep
for key, acl in desired_acl_by_key.items():

    if key not in current_acl_by_key:
        print(f"[CREATE] ACL: {acl['description']}")

        plan.append({
            "action": "create",
            "resource": "acl",
            "data": acl
        })

    else:
        print(f"[KEEP] ACL: {acl['description']}")


# Identify unwanted or duplicate ACL entries
seen_acl_keys = set()

for acl in current_acls["items"]:

    key = acl_key(acl)

    if key not in desired_acl_by_key or key in seen_acl_keys:
        print(f"[DELETE] ACL ID {acl['id']}: {acl.get('description')}")

        plan.append({
            "action": "delete",
            "resource": "acl",
            "id": acl["id"]
        })

    seen_acl_keys.add(key)



print("\n=== Complete Stored Plan ===")

for change in plan:
    print(change)

print(f"\nTotal changes required: {len(plan)}")



# PART 6: Dry-run mode

if args.dry_run:
    print("\nDry run complete. No changes were made.")
    sys.exit(0)


# PART 7: Apply changes

if not plan:
    print("\nConfiguration already matches intent.")

else:
    print("\nProceeding to apply changes...")
    apply_plan(client, plan)


# PART 8: Verify configuration

success = verify_config(client, config["vlans"], config["acl"])

if not success:
    sys.exit(1)

sys.exit(0)

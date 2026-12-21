
## 1. How does sync.py decide what to change? Walk through one VLAN that was created, one that was renamed or deleted, and one ACL entry.
    - The 'sync.py' script reads the desired VLAN and ACL configurations from 'intent.yaml'. It then retrieves the current configurations from the API using GET requests and compares them with the desired configurations to generate a change plan.
    - VLAN Creation: VLAN 30 for guests was defined in the 'intent.yaml' but did not exist in the current configuration. Thus, the script added it to the change plan and created it using a PUT request to '/api/v1/vlans/30'.
    - VLAN Deletion: VLAN 99 of old-guest existed in the current configuration but was not defined in 'intent.yaml'. Thus the script added it to the change plan and removed it using a DELETE request to '/api/v1/vlans/99'.
    - ACL Creation: The ACL entry for guests-no-ssh was defined in 'intent.yaml' to deny TCP traffic from guests to servers, but no ACL entries existed in the current configuration. Thus, the script created it using a POST request to '/api/v1/acl/entries' with an Idempotency-Key to prevent duplicate entries during retries.

## 2. For each kind of request your script sends, why is it safe to retry — or why doesn't your script retry it?
    - GET (retrieve VLANs and ACL entries): GET requests are safe to retry because they only retrieve information from the API without modifying its configuration. Repeating a GET request does not create, update or delete any resources.
    - PUT (create or update VLANs): PUT requests are idempotent because they target a specific VLAN ID and set it to the desired configuration. If the original request succeeds but its response is lost, retrying the same request will result in the same VLAN configuration without creating duplicates
    - DELETE (remove VLANs and ACL entries): DELETE requests are idempotent because deleting the same resource multiple times results in the resource remaining absent. If the original deletion succeeds but its response is lost, a retry may return HTTP 404. The script accepts this response because the resource has already been removed.
    - POST (create ACL entries): POST requests are not naturally idempotent because repeating the same request may create duplicate ACL entries. To prevent this, the script generates a unique Idempotency-Key before the first attempt and reuses the same key for all retries of that request. This allows the server to recognise repeated requests and prevents duplicate ACL entries.
    - POST (authentication): Retrying authentication requests is acceptable because they obtain an authentication token rather than modify the VLAN or ACL configuration. If a token expires, the script logs in again to obtain a new token before retrying the original request.
    

## 3. VLANs have PUT; ACL entries only have POST. How did that change your design, and how do you choose each Idempotency-Key? What would go wrong with a new key for every attempt — or the same key for every run?
    - VLANs use PUT because it is naturally idempotent, whereas ACL creation uses POST, which may create duplicates when retried. Therefore, the script generates a unique Idempotency-Key using uuid.uuid4() for each ACL creation operation and reuses it across all retry attempts.
    - Generating a new key for every retry could create duplicate ACL entries because the server would treat each attempt as a new request. Using the same key for every run could cause legitimate new requests to be treated as previously processed requests.

## 4. What happens if two people run sync.py with different intents at the same moment? What would the API need to make that safe?
    - A race condition could occur because both scripts may read the same initial configuration and generate conflicting change plans. One script could overwrite or delete changes made by the other, resulting in an inconsistent configuration.
    - The API could implement configuration locking to allow only one synchronisation operation at a time, or version control with conditional requests (such as ETags and If-Match) to detect and reject conflicting changes.

## 5. Where are your credentials, and how did you make sure no token or password is in your repository?
    - The credentials are stored in environment variables (LAB_USERNAME and LAB_PASSWORD) rather than hardcoded in sync.py. Authentication tokens are stored temporarily in memory during execution and are not written to files. The script only prints whether a token was received, not its actual value.

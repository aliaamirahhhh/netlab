# LAB 2

## 1. What's the difference between the network's data model and its serialisation? Use your YAML and JSON files as the example.

## 2. Why was it better to catch the duplicate addresses in check() than with pingall? And what did IPv6 notice that IPv4 didn't?

## 3. What does git diff give you that copying files into folders named topology-v2-final doesn't?



# LAB 4

## 1. Why did the first firewall rule in Step 3 have no effect, and why does blocking h1 → h3 also break h3 → h1?
   - The first firewall rule had no effect since it had the same default priority as the existing forwarding rule (32768). Both rules matched the packet and OpenFlow does not guarantee which overlapping rule it chooses, thus the forwarding rule was chosen first. To overcome this, the firewall's priority was increased for it to take precedence.
   - Blocking h1 -> h3 also breaks h3 -> h1 since pings require both Echo Requestand Echo Reply. While the firewall rule blocks packets from h1 to h3, it also blocks Echo Replies sent by h1 when h3 initiates a ping, thus causing the ping to fail.
  
## 2. In Step 5, why did one conversation survive the controller failure and another didn't?
   - The conversation between h1 -> h2 survived since there was already a forwarding rule in the switch's flow table. It's stored in cache until its idle timeout of 60 seconds expires. While the h1 -> h3 conversation was never established, thus the switch could not obtain any instructions to forward the packet.
  
## 3. Secure or standalone: which would you choose for a campus network, and what does the other one cost you?
   - I would choose Secure mode for more security and a more centralised network management, since it does not automatically fallback to Standalone mode, preventing unauthorized and or unexpected behavior. Although the Standalone mode would be helpful to provide network availability when a controller fails, redundant controllers is to be applied in a Secure mode to reduce the risk of network disruption.



# LAB 7

## 1. What does docker network inspect apilab show, and how is it built from Week 6's building blocks?
- The command 'docker network inspect apilab' displays the configuration and connected containers for the Docker network 'apilab'. It shows information such as the network metadata, network driver (e.g, bridge), IP address management (IPAM) settings, containers attached to the network, including their assigned IP and MAC addresses.

- When Docker connects a container to a bridge network, it creates an isolated network namespace for the container. The container has a virtual network interface connected through a veth pair that connects the container's interface to the Docker bridge, which acts like a virtual switch to forward traffic between connected containers. Docker also assigns IP addresses and manages network connectivity. Additionally, Docker uses PID and mount namespaces to isolate container processes and filesystem views where containers share the host's Linux kernel but have isolated environments.

## 2. For each status code in Step 2, what should a client do next — and which of them should it never retry?
| Status Code | Client Behaviour |
| ----------- | ---------------- |
| 404 Not Found | Check the resource ID or URL. Do not retry the same request unchanged. |
| 405 Method Not Allowed | Use the correct HTTP method. Do not retry with the same method. |
| 400 Bad Request | Fix the request before retrying |
| 422 Unprocessable Entity | Correct the request data before retrying |
| 409 Conflict | Resolve the conflict before retrying |
| 403 Forbidden | Obtain the required permissions. Do not retry without authorization. |
| 429 Too Many Requests | Wait for the duration specified by the Retry-After header before retrying |

- A 4xx code indicates a client error, where the client sent a flawed or unauthorized request. Thus, a client should not automatically retry the same request unchanged before correcting the underlying issue

## 3. Why did retry_naive.py create duplicates, and how exactly does your fix prevent them? Why must the Idempotency-Key be chosen once, before the first attempt?
- The 'retry_naive.py' script created duplicate ACL entries because it retried a POST request whenever it did not receive a response. However, the server may have successfully created the ACL entry, but the response was maybe lost. Thus, when another POST request was sent again, the server processes it as a new request, causing duplicate entries.
- The 'retry_safe.py' on the other hand uses an Idempotency-Key header, which is used in every retry attempt. The key must be generated once before the first attempt because generating a new key for every retry would cause the server to treat each attempt as a different operation, and potentially create duplicate entries. Thus, the same key is reused for all retries of the same operation as the API can recognise repeated requests with the same key and same body, so instead of creating another ACL entry, it returns a the original result with a 'Idempotent-Replayed: true' response header to indicate that the request was replayed.

## 4. How many requests did inventory.py send to read your devices, and why more than the number of pages?
- Since the script uses a page limit of 10 devices, the minimum number of pages to retrieve 280 devices is supposely 28 pages.

- In Step 5, the script retrieved 280 devices using 38 HTTP requests, while in Step 6, the script retrieved 280 devices using 43 HTTP requests.

- The number of requests was higher than the number of pages because the client had to handle additional login requests to obtain authentication tokens, HTTP 429 responses caused by rate limiting, HTTP 503 responses caused by temporary server unavailability, and HTTP 401 responses caused by expired tokens.

## 5. What did you find in the OpenAPI document that you'd never have guessed?
- Maximum pagination limit: The devices endpoint accepts a maximum limit of 50, with a default of 20.

- ACL entry methods: The /api/v1/acl/entries/{id} endpoint supports GET to read an ACL entry and DELETE to delete an ACL entry.

- Idempotency-Key behaviour: Reusing the same key with the same request body returns the original result. Reusing it with a different body is rejected with HTTP 422 (Unprocessable Entity).

- Site filtering: The devices endpoint supports a site query parameter to retrieve devices from a specific site. The accepted values are kl-hq, pj-dc, penang, and johor.
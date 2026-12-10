# LINE text ingress

X.A.A. accepts bounded LINE Messaging API text events and postback action data from explicitly allowlisted private users, groups, and multi-person rooms. For groups and rooms, both the sender and conversation ID must be allowlisted. Each accepted event becomes an idempotent Observe-mode run routed only through the selected LM Studio model. The event content is untrusted input; the run receives no workspace, saved memory, or tool grants. X.A.A. does not send replies to LINE in this slice.

## Configure

1. In the LINE Developers Console, open the Messaging API channel and copy its channel secret.
   To receive group messages, enable **Allow bot to join group chats** for the Messaging API channel.
2. Obtain the exact LINE user IDs and, optionally, group or multi-person room IDs that you intend to authorize from a trusted source. User IDs begin with `U`, group IDs with `C`, and room IDs with `R`; each ID has 32 lowercase hexadecimal characters after its prefix. Group and room messages are accepted only when both their sender and conversation are allowlisted. X.A.A. ignores unallowlisted events and does not log their message bodies or expose them through the owner API.
3. In X.A.A., open **Integrations → Messaging channels → LINE**. Enter the channel secret and comma-separated authorized user IDs; optionally add group IDs and multi-person room IDs, then save. The secret and all allowlists are stored together in Windows Credential Manager; the API returns counts only.
4. Configure the LINE webhook URL to reach `POST /webhooks/line` through an owner-managed public HTTPS reverse proxy. Limit that proxy route to this single path and forward to the X.A.A. loopback API; do not expose the owner API. X.A.A. does not provide a public relay or tunnel.
5. Send a private text message from an allowlisted user, or a text message in an allowlisted group or multi-person room from an allowlisted user. Confirm that a single Observe-mode run appears in X.A.A.

The webhook verifies `X-Line-Signature` over the exact request bytes before parsing JSON. A request is capped at 1 MiB and 100 events; accepted text is capped at 5,000 characters and postback action data at 300 characters. Postback date/time parameters are ignored. `webhookEventId` binds retries to the original run; reusing an ID with changed content returns a conflict. Invalid signatures are rejected. Media, reply-token delivery, push messages, and cross-channel identity linking are not supported yet.

The local acceptance tests cover signature rejection, bounds, private-user, group/user, room/user, and postback allowlists, event replay, changed-content conflict, no-memory/no-tool run scope, and the desktop settings flow. No live LINE account or public HTTPS reverse proxy has been tested.

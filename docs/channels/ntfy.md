# ntfy protected-topic channel

The ntfy adapter connects one inbound topic and one reply topic to the shared X.A.A. run coordinator. Open **Tools & integrations → Messaging channels → ntfy** to configure it.

## Configure topics and credentials

1. On your ntfy server, create a topic that is not public and configure server-side access so only intended senders can publish to the inbound topic. Limit readers to the X.A.A. read credential. ntfy publisher titles do not authenticate senders; everyone allowed to publish is part of the same trust boundary.
2. Create a read token for the inbound topic and a publish token limited to the reply topic. Use separate credentials with only the permissions each operation needs.
3. In X.A.A., enter the HTTPS server origin, inbound topic, optional reply topic, and both tokens. If the reply topic is blank, X.A.A. publishes replies to the inbound topic. Select **Save ntfy settings**. The tokens are stored separately in Windows Credential Manager and are not returned by the status API.
4. Confirm the displayed server and topic. **Disable ntfy** stops the adapter and removes its saved settings and tokens.

The server URL must be HTTPS. Plain HTTP is accepted only for a loopback development fixture. The topic is shared: X.A.A. cannot determine which individual publisher sent an event. Inbound text and titles are untrusted, and each accepted message creates an isolated Observe-mode run without a workspace or channel-granted tools.

## Replies and uncertain delivery

The adapter deduplicates event IDs within the configured server/topic and ignores its own tagged replies. It publishes a bounded text response after a run reaches a terminal state. A failed connection or server response can leave delivery uncertain; X.A.A. records this as **unknown** and does not retry automatically.

If a reply needs review, inspect the configured reply topic first. Choose **I checked; mark delivered** if it arrived, or **I checked; retry reply** if it did not. Confirm the follow-up prompt. Retrying can create a duplicate if the original publish succeeded but its acknowledgement was lost.

Fixture tests cover URL/topic validation, topic isolation, event deduplication, API credential handling, stream and publish requests, migration, and desktop controls. They do not verify a live ntfy server or its access-control configuration. Check the server's ACLs before enabling this channel.

# SMS and WhatsApp staging configuration

Training can send fictional verification codes and simulated updates to its private inbox. The restricted Render demo keeps both channels off. Operational notifications in the application work independently of these settings.

## Approved staging

Use a dedicated Twilio account, approved senders, and templates reviewed for the organisation and language. In each organisation’s Communication settings, save its account SID, Messaging Service SID and Content SIDs. Verification templates use variable 1 for the code. Other templates use fixed, nonclinical text. MedLoop supports Indian mobile numbers and English or Kannada.

On both the API and worker, mount the following private files outside the source tree. Set each variable to its absolute file path.

| Variable | File contents |
| --- | --- |
| TWILIO_SECRET_FILE | Twilio account auth token for the account identified by TWILIO_USER |
| CONTACT_KEY_FILE | A Fernet key generated once using the installed cryptography library |
| TWILIO_APPROVALS_FILE | Operator-approved organisation, service and exact template mappings |

An example of the approvals file structure follows. Replace the placeholders with reviewed identifiers. Use a separate mapping for each enabled event, language and channel.

```json
{"Example Clinic":{"service":"<Messaging Service SID>","templates":{"sms/English/verify":"<verification Content SID>","sms/English/reminder":"<reminder Content SID>"}}}
```

Set TWILIO_USER to the account SID. Use the public HTTPS origin without a trailing slash for PUBLIC_ORIGIN. After approval, enable EXTERNAL_COMMUNICATIONS and each intended DELIVERY_SMS or DELIVERY_WHATSAPP channel with the value approved. Staging also requires the existing TLS, database role and cookie settings. On Render, mount these as secret files on both processes. Preserve the contact key in private backups. Replacing it requires re-verifying destinations.

Configure the Messaging Service inbound webhook to POST to /api/notification-hooks/twilio and enable Advanced Opt-Out for the relevant senders. A signed STOP disables the channel. Resuming requires the patient’s permission through the clinic. MedLoop sets the per-message status callback address on outgoing notifications. Only the matching signed receipt can confirm delivery. An uncertain submission waits for a receipt or operator investigation. A known rate-limit refusal retries with backoff.

## Local verification

Use a disposable database and the project test environment. Run test_messaging.py for verification codes, both channels, STOP, provider timeouts, rate limits, receipt replay and assignment-scoped parcel notices. The transport used by these tests runs entirely in process.

Provider references are in [Twilio’s message API](https://www.twilio.com/docs/messaging/api/message-resource) and [webhook security guide](https://www.twilio.com/docs/usage/webhooks/webhooks-security).

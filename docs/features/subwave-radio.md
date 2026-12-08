# SUB/WAVE radio

Downtify can relay an optional SUB/WAVE station to administrators. It keeps
station credentials on the server and uses SUB/WAVE for streaming and mixing.

1. Set `DOWNTIFY_SUBWAVE_URL` to the station's HTTP or HTTPS origin, with no
   embedded credentials or URL path. Prefer HTTPS between hosts.
2. Mount a credential file containing the station's `ADMIN_USER` and
   `ADMIN_PASS` on the Downtify server. Set
   `DOWNTIFY_SUBWAVE_CREDENTIALS` to that file's path.
3. Open **Settings → General → Radio** to enable the relay, check the API and
   preview the station. The connection check authenticates to the controller.
4. Choose the optional 4, 10 or 16 second fade. The selected profile stays
   pending until a playback request finds no connected listeners and the
   station confirms the mixer's restart.

The station's stream and cover endpoints must be reachable by the Downtify
server. The initial connector targets a trusted private network deployment
with no separate SUB/WAVE listener password. The Downtify API still requires
an administrator session or an administrator's paired device.

The additive client API is documented in the mobile client contract.

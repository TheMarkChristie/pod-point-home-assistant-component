# Pod Point integration (fork) changelog

## 2.1.2

Bundles podpointclient 1.7.3. Needs Home Assistant 2026.2.0 or newer.

- **Saving the options no longer breaks the integration.** The entry stayed "Loaded" with every entity unavailable until
  Home Assistant was restarted. Home Assistant now reloads the entry itself.
- **A charger linked after set-up now gets its entities** on the next poll. Before, the integration stopped polling an
  account with no charger.
- **The charge now and stop services say why they cannot run** when the account does not have exactly one charger,
  instead of failing with an unrelated error.
- **Less personal data in entity attributes**, so less of it is kept by the recorder: the account balance sensor now
  carries only the account id, balance and currency (no email, names, phone numbers or billing address), and charger
  entities no longer carry the charger's latitude and longitude. Automations that read those attributes need changing.
  History already recorded is not removed.
- A charge override that is neither active nor manual no longer stops entity updates.
- The version in the startup log and the issue tracker link now match this fork.
- The test suite runs on current Home Assistant again.

## 2.1.1

- Bundles podpointclient 1.7.2: an account with no charger yet can be set up.

## 2.1.0

- Sign-in with an SMS second factor (the client is bundled inside the integration).

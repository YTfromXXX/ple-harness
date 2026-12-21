# ppc_sdk — the toolbox

Python modules behind the Sonnet browser and the Kaggle drive. A few to know:

- `sigma2.py` keys, signatures, BIP39 recovery.  `keyreg.py` public-key registration.
- `candy.py` the two Gemini keys and the Placeholder rule.  `keysim.py` why a shared key breaks and a signed token works.
- `quiz.py` the car-navigation quiz bank (`--lang ja|en`).  `sonnetdrive.py` the drive simulator and score.
- `cli.py` the command line: `python -m ppc_sdk quiz|drive|keysim|candy ...`.

Secrets are read from the environment only and are never returned by a function here.

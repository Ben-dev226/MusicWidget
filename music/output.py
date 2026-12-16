"""Choix de la sortie audio. Qt ne suit pas tout seul la sortie par défaut de Windows :
sans ceci, des écouteurs branchés après le démarrage restent muets."""


def device_id(device) -> str:
    return bytes(device.id()).decode("utf-8", "replace")


def choose(devices, default, wanted: str):
    """La sortie choisie si elle est branchée, sinon celle par défaut de Windows."""
    for device in devices:
        if wanted and device_id(device) == wanted:
            return device
    return default

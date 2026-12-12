"""Fausse lecture vocale : renvoie des octets « mp3 » qui contiennent le nom de la voix."""
LECTURES = []


class Communicate:
    def __init__(self, texte, voix):
        self.texte, self.voix = texte, voix
        LECTURES.append((texte, voix))

    async def stream(self):
        yield {"type": "audio", "data": b"ID3" + self.voix.encode() + b" " * 2000}

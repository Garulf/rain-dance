const audio = document.querySelector("audio");
let controller;

export function stopStream() {
  controller?.abort();
  controller = null;
  audio.pause();
  if (audio.src.startsWith("blob:")) URL.revokeObjectURL(audio.src);
  audio.removeAttribute("src");
  audio.load();
}

export function startStream(id, onError) {
  const url = "/stream/" + id + ".mp3";
  if (!window.MediaSource?.isTypeSupported("audio/mpeg")) {
    audio.src = url;
    return audio.play();
  }
  const source = new MediaSource();
  controller = new AbortController();
  const { signal } = controller;
  audio.src = URL.createObjectURL(source);
  source.addEventListener(
    "sourceopen",
    () => {
      appendAudio(source, url, signal).catch((error) => {
        if (!signal.aborted) onError(error);
      });
    },
    { once: true, signal },
  );
  return audio.play();
}

async function appendAudio(source, url, signal) {
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error("The audio stream is unavailable.");
  const buffer = source.addSourceBuffer("audio/mpeg");
  const reader = response.body.getReader();
  const doneUpdating = () =>
    new Promise((resolve) =>
      buffer.addEventListener("updateend", resolve, { once: true, signal }),
    );
  while (!signal.aborted) {
    const packet = await reader.read();
    if (packet.done) break;
    if (
      buffer.buffered.length &&
      audio.currentTime - buffer.buffered.start(0) > 45
    ) {
      buffer.remove(0, audio.currentTime - 10);
      await doneUpdating();
    }
    buffer.appendBuffer(packet.value);
    await doneUpdating();
  }
  if (source.readyState === "open") source.endOfStream();
}

// speech <wav> <locale> <start-end> ...  -> JSON on stdout: one [{w, s, e, p}] per span, seconds on the wav's timeline.
import AVFoundation
import Speech

struct Fail: Error, CustomStringConvertible { let description: String }

func words(_ path: String, _ locale: Locale, _ from: Double, _ to: Double) async throws -> [[String: Any]] {
  let t = SpeechTranscriber(locale: locale, transcriptionOptions: [], reportingOptions: [], attributeOptions: [.audioTimeRange, .transcriptionConfidence])
  let analyzer = SpeechAnalyzer(modules: [t])
  // cut the span into its own file: the analyzer reads whole files
  let src = try AVAudioFile(forReading: URL(fileURLWithPath: path))
  let sr = src.processingFormat.sampleRate, first = min(AVAudioFramePosition(from * sr), src.length)
  let n = AVAudioFrameCount(min(AVAudioFramePosition(to * sr), src.length) - first)
  guard n > 0, let buf = AVAudioPCMBuffer(pcmFormat: src.processingFormat, frameCapacity: n) else { return [] }
  src.framePosition = first
  try src.read(into: buf, frameCount: n)
  let tmp = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".wav")
  defer { try? FileManager.default.removeItem(at: tmp) }
  do { let out = try AVAudioFile(forWriting: tmp, settings: src.fileFormat.settings); try out.write(from: buf) }
  let results = Task { () -> [[String: Any]] in
    var out: [[String: Any]] = []
    for try await r in t.results {
      for run in r.text.runs {
        let w = String(r.text[run.range].characters).trimmingCharacters(in: .whitespacesAndNewlines)
        guard !w.isEmpty, let tr = run.audioTimeRange else { continue }
        let r3 = { (x: Double) in (x * 1000).rounded() / 1000 }
        out.append(["w": w, "s": r3(tr.start.seconds + from), "e": r3(tr.end.seconds + from), "p": ((run.transcriptionConfidence ?? 1) * 100).rounded() / 100])
      }
    }
    return out
  }
  if let last = try await analyzer.analyzeSequence(from: AVAudioFile(forReading: tmp)) { try await analyzer.finalizeAndFinish(through: last) }
  else { await analyzer.cancelAndFinishNow() }
  return try await results.value
}

@main struct Main {
  static func main() async {
    let a = CommandLine.arguments, locale = Locale(identifier: a[2])
    do {
      if !(await SpeechTranscriber.installedLocales.map(\.identifier).contains(a[2])) {
        let can = await SpeechTranscriber.supportedLocales.map(\.identifier)
        guard can.contains(a[2]) else { throw Fail(description: "macOS cannot transcribe \(a[2]). It can do: \(can.sorted().joined(separator: " "))") }
        FileHandle.standardError.write(Data("macOS is downloading its speech model for \(a[2]), once\n".utf8))
        let t = SpeechTranscriber(locale: locale, transcriptionOptions: [], reportingOptions: [], attributeOptions: [])
        try await AssetInventory.assetInstallationRequest(supporting: [t])?.downloadAndInstall()
      }
      var out: [Any] = []
      for span in a[3...] { // one at a time on purpose: the Neural Engine runs one job at once, 4 in parallel took 3x longer
        let t = span.split(separator: "-").map { Double($0)! }
        out.append(try await words(a[1], locale, t[0], t[1]))
      }
      FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: out))
    } catch { FileHandle.standardError.write(Data("\(error)\n".utf8)); exit(1) }
  }
}

// matte speaker <dir> : for every <dir>/NNNNN.bmp writes i_NNNNN.png (sharp whole-subject mask) and p_NNNNN.png (soft
//                       person mask), prints "NNNNN x y w h" for the largest face (pixels, top-left origin)
// matte photo <in> <out.png> : subject mask of one picture; exit 3 if no subject is found
import Vision
import CoreImage
import Foundation
let ctx = CIContext(), gray = CGColorSpaceCreateDeviceGray(), a = CommandLine.arguments
func save(_ b: CVPixelBuffer, _ w: CGFloat, _ h: CGFloat, _ p: String) throws {
  var i = CIImage(cvPixelBuffer: b); i = i.transformed(by: CGAffineTransform(scaleX: w / i.extent.width, y: h / i.extent.height))
  try ctx.writePNGRepresentation(of: i, to: URL(fileURLWithPath: p), format: .L8, colorSpace: gray)
}
if a[1] == "photo" {
  let img = CIImage(contentsOf: URL(fileURLWithPath: a[2]))!, h = VNImageRequestHandler(ciImage: img), r = VNGenerateForegroundInstanceMaskRequest()
  try h.perform([r]); guard let o = r.results?.first, !o.allInstances.isEmpty else { exit(3) }
  try save(try o.generateScaledMaskForImage(forInstances: o.allInstances, from: h), img.extent.width, img.extent.height, a[3])
} else {
  let seq = VNSequenceRequestHandler(), person = VNGeneratePersonSegmentationRequest()
  person.qualityLevel = .accurate; person.outputPixelFormat = kCVPixelFormatType_OneComponent8
  for f in try FileManager.default.contentsOfDirectory(atPath: a[2]).filter({ $0.hasSuffix(".bmp") }).sorted() { try autoreleasepool {
    let n = String(f.dropLast(4)), img = CIImage(contentsOf: URL(fileURLWithPath: a[2] + "/" + f))!, W = img.extent.width, H = img.extent.height
    let h = VNImageRequestHandler(ciImage: img), r = VNGenerateForegroundInstanceMaskRequest(), face = VNDetectFaceRectanglesRequest()
    try h.perform([r, face]); try seq.perform([person], on: img)
    if let o = r.results?.first { try save(try o.generateScaledMaskForImage(forInstances: o.allInstances, from: h), W, H, a[2] + "/i_\(n).png") }
    if let o = person.results?.first { try save(o.pixelBuffer, W, H, a[2] + "/p_\(n).png") }
    if let b = face.results?.map({ $0.boundingBox }).max(by: { $0.width < $1.width }) { print(n, b.minX * W, (1 - b.maxY) * H, b.width * W, b.height * H) }
  } }
}

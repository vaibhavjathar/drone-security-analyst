import Foundation
import Vision

// Classify scenes on-device. Images and identifiers stay out of the result.
let request = VNClassifyImageRequest()
let input = FileHandle.standardInput.readDataToEndOfFile()
let handler = VNImageRequestHandler(data: input, options: [:])
try handler.perform([request])
let results = (request.results ?? []).prefix(8).filter { $0.confidence >= 0.12 }
let output = results.map { ["label": $0.identifier, "score": $0.confidence] as [String: Any] }
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: output))

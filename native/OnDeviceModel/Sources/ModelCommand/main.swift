// Tries the model from a script: one request per line on the standard input, its events on the standard output, each with
// the milliseconds since the request came in. pakete/app/tests/device_model/evaluate.py talks to it.

import Foundation
import OnDeviceModel

let model = OnDeviceModel()
while let line = readLine() {
    let start = ContinuousClock.now
    for try await event in try await model.handle(Data(line.utf8)) {
        let milliseconds = (ContinuousClock.now - start) / .milliseconds(1)
        let text = String(decoding: event, as: UTF8.self).trimmingCharacters(in: .newlines)
        print("{\"ms\":\(Int(milliseconds)),\"event\":\(text)}")
        fflush(stdout)
    }
    print("{\"ms\":\(Int((ContinuousClock.now - start) / .milliseconds(1))),\"event\":null}")
    fflush(stdout)
}

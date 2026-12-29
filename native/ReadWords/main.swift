// `read-words picture ...`: one line of JSON for each picture, what the app would hand to the page, or the reason why not.
// Used by scripts/native-compare.py.

import Foundation

for path in CommandLine.arguments.dropFirst() {
    do {
        let words = try await TextReader().read(try Pictures.of(try Data(contentsOf: URL(filePath: path))))
        FileHandle.standardOutput.write(words + Data("\n".utf8))
    } catch let refusal as Refusal {
        print("{\"refused\": \"\(refusal.code)\"}")
    }
}

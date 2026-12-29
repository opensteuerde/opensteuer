/// How many of the sources fit into a room of `tokens`, the best first; the first that does not fit ends the list, so that
/// a worse source never takes the place of a better one.
func fitting(_ sizes: [Int], into tokens: Int) -> Int {
    var left = tokens
    for (index, size) in sizes.enumerated() {
        left -= size
        if left < 0 { return index }
    }
    return sizes.count
}

/// Tokens of a text where the system cannot count them (before 26.4). Apple names three to four characters per token for
/// languages like English; German words are longer and rarer, so this counts more than there are.
func estimatedTokens(_ text: String) -> Int {
    text.utf8.count / 2 + 1
}

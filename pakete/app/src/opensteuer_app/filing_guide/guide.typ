// Companion for filling in the official forms. All texts and values come from the JSON input as data.
#let d = json(bytes(sys.inputs.data))
#let t = d.texts
#let ink = rgb("#17181c")
#let soft = rgb("#5a5f6b")
#let line-colour = rgb("#c3c7cf")
#let marker = rgb("#ffdd2d")

#set document(title: d.title, author: d.author)
#set text(font: "Schibsted Grotesk", size: 12pt, fill: ink, lang: "de", region: "DE", fallback: true)
#set par(leading: 0.6em, spacing: 0.9em)
#set page(
  paper: "a4",
  margin: (x: 20mm, top: 24mm, bottom: 24mm),
  header: context if counter(page).get().first() > 1 {
    set text(9.5pt, fill: soft)
    grid(columns: (1fr, auto), d.title, d.author)
    v(-0.5em)
    line(length: 100%, stroke: 0.5pt + line-colour)
  },
  footer: context {
    set text(9.5pt, fill: soft)
    let page-text = t.page.replace("{page}", str(counter(page).get().first())).replace("{pages}", str(counter(page).final().first()))
    grid(columns: (1fr, auto), t.notice, page-text)
  },
)
#show heading.where(level: 1): it => block(below: 1.1em, text(22pt, weight: 700, it.body))
#show heading.where(level: 2): it => block(above: 1.8em, below: 0.9em, text(15pt, weight: 700, it.body))

#let tick-box = box(width: 5.5mm, height: 5.5mm, radius: 1mm, stroke: 1pt + ink)

// Cover
#v(8mm)
#block(below: 1.5em, text(12pt, fill: soft, d.author))
#block(below: 1.4em, {
  show heading: it => text(32pt, weight: 700, it.body)
  heading(level: 1, d.title)
})
#block(width: 100%, fill: if d.amount != none { marker } else { rgb("#eaecef") }, radius: 4mm, inset: 8mm, {
  text(14pt, d.result_label)
  if d.amount != none {
    v(0.1em)
    text(38pt, weight: 700, d.amount)
  }
})
#text(10.5pt, fill: soft, [#t.estimate #d.disclaimer])

#if d.deadline != none { block(above: 1.6em, text(14pt, weight: 700, d.deadline)) }

== #t.steps_title
#enum(spacing: 0.9em, ..d.steps)

== #t.forms_title
#for form in d.forms {
  block(spacing: 0.8em, grid(columns: (9mm, 1fr, auto), align: horizon, tick-box, strong(form.title), text(fill: soft, form.count)))
}

// Forms: a short one stays in one piece; a long one names itself again on every page.
#pagebreak(weak: true)
#for form in d.forms {
  block(above: 3em, breakable: form.lines.len() > 7, {
    block(below: 0.9em, sticky: true, text(10.5pt, fill: soft, form.position))
    heading(level: 1, form.title)
    if form.own.len() > 0 {
      block(width: 100%, below: 1.4em, stroke: (paint: soft, thickness: 1pt, dash: "dashed"), radius: 2mm, inset: 4mm, {
        strong(t.own_title)
        list(spacing: 0.7em, ..form.own)
      })
    }
    table(
      columns: (15mm, 17mm, 1fr, 48mm),
      align: (center + horizon, left + horizon, left + horizon, right + horizon),
      stroke: (x: none, y: 0.5pt + line-colour),
      inset: (x: 2mm, y: 3.2mm),
      table.header(
        ..t.columns.enumerate().map(((index, name)) => text(10pt, fill: soft, if index == 2 { context { if query(heading.where(level: 1).before(here())).last().location().page() < here().page() { strong(form.title) } else { name } } } else { name })),
      ),
      ..form.lines.map(row => (
        table.cell(breakable: false, if row.value == none { [] } else { tick-box }),
        text(16pt, weight: 700, row.line),
        {
          text(12pt, row.label)
          for more in row.more { linebreak(); text(10pt, fill: soft, more) }
        },
        if row.value == none { text(11pt, t.missing) } else { text(14pt, weight: 700, row.value) },
      )).flatten(),
    )
    if form.edata { text(10pt, fill: soft, t.edata_help) }
  })
}

// Documents and calculation: on the page that is left, each in one piece where it fits.
#v(3em, weak: true)
= #t.documents_title
#let entries(items) = for item in items {
  block(spacing: 1em, breakable: false, grid(columns: (9mm, 1fr), tick-box, {
    strong(item.label)
    for more in item.more { linebreak(); text(10.5pt, fill: soft, more) }
  }))
}
== #t.send_title
#if d.send.len() == 0 [#t.send_none] else {
  t.copies
  entries(d.send)
}
#if d.keep.len() > 0 {
  heading(level: 2, t.keep_title)
  t.keep_hint
  entries(d.keep)
}

// Calculation
#if d.blocks.len() > 0 {
  v(3em, weak: true)
  block(breakable: d.blocks.map(part => part.rows.len()).sum() > 24, {
  heading(level: 1, t.calculation_title)
  for part in d.blocks { block(breakable: part.rows.len() > 12, {
    heading(level: 2, part.title)
    for row in part.rows {
      let weight = if row.total { 700 } else { 400 }
      block(width: 100%, above: 0pt, below: 0pt, inset: (y: 2mm), stroke: (top: if row.total { 1pt + ink } else { 0.5pt + line-colour }),
        grid(columns: (1fr, auto), column-gutter: 6mm, text(11.5pt, weight: weight, row.label), text(11.5pt, weight: weight, row.amount)))
    }
  }) }
  })
}

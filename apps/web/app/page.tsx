import {
  Accessibility,
  ArrowRight,
  Brain,
  FlaskConical,
  ScanSearch,
  SlidersHorizontal,
} from "lucide-react";
import Link from "next/link";

import { Brand } from "@/components/Brand";
import { ExampleButton } from "@/features/workspace/ExampleButton";

const REPOSITORY = "https://github.com/John-Tenkorang-Anim/accesslayer";

const PILLARS = [
  {
    id: "document-intelligence",
    Icon: Brain,
    title: "Document intelligence",
    text: "Reading order, headings, lists, footnotes and references are recovered from the page layout and stored as a typed Semantic IR.",
  },
  {
    id: "visual-understanding",
    Icon: ScanSearch,
    title: "Visual understanding",
    text: "Each figure is kept as vector SVG or the original image, together with its caption, the words printed in it, the sentences that mention it and its page.",
  },
  {
    id: "personalized-reading",
    Icon: SlidersHorizontal,
    title: "Personalized reading",
    text: "Text size, spacing, font, colors, line length, tables as lists, equations in words and read aloud. Your choices are saved for every document.",
  },
  {
    id: "accessibility-infrastructure",
    Icon: Accessibility,
    title: "Accessibility infrastructure",
    text: "Output is semantic HTML and MathML that screen readers can navigate. Everything works from the keyboard, and each part links to its place in the original.",
  },
  {
    id: "open-research",
    Icon: FlaskConical,
    title: "Open-source research",
    text: "AccessBench scores reading order, structure, tables and equations against annotated documents.",
  },
];

const STAGES = [
  ["Reading the document", "Text, fonts and drawings are read from the file itself."],
  ["Detecting layout", "Columns, figures, tables and display equations are found on each page."],
  ["Recovering reading order", "Blocks are put in the order a person reads them, across columns."],
  ["Identifying structure", "Headings, paragraphs, lists, captions, footnotes and references."],
  ["Understanding figures", "Each figure is exported as itself, with its caption and labels."],
  ["Reconstructing tables", "Rows, columns and header cells, values exactly as printed."],
  ["Processing equations", "Math is rebuilt from where its symbols sit, as MathML and LaTeX."],
  ["Validating", "The result is checked against the Semantic IR schema before anyone reads it."],
];

export default function LandingPage() {
  return (
    <div className="landing">
      <header className="landing-header">
        <div className="landing-inner landing-bar">
          <Brand />
          <nav aria-label="Site" className="landing-nav">
            <ul role="list">
              <li>
                <a href="#product">Product</a>
              </li>
              <li>
                <a href="#how">How it works</a>
              </li>
              <li>
                <a href="#research">Research</a>
              </li>
              <li>
                <a href="#developers">Developers</a>
              </li>
              <li>
                <a href={REPOSITORY}>GitHub</a>
              </li>
            </ul>
          </nav>
          <Link href="/workspace" className="button button-small">
            Open workspace
          </Link>
        </div>
      </header>

      <main id="main" tabIndex={-1}>
        <section className="hero landing-inner" aria-labelledby="hero-title">
          <div className="hero-copy">
            <p className="eyebrow">Open source</p>
            <h1 id="hero-title">Accessible versions of your documents.</h1>
            <p className="lead">
              AccessLayer rebuilds a paper, a book, a homework sheet or a résumé as structured
              text: headings in order, real tables, equations as MathML, code you can edit and
              run, and figures with their captions and the words printed in them. Read it with a
              screen reader, at any size, or aloud.
            </p>
            <div className="hero-actions">
              <Link href="/workspace#upload" className="button">
                Upload a document
                <ArrowRight size={18} aria-hidden="true" />
              </Link>
              <ExampleButton />
            </div>
            <p className="hint">
              PDF, EPUB, MOBI, FB2, XPS and plain text. Nothing is sent to an AI service unless
              you turn that on.
            </p>
          </div>
          <HeroVisual />
        </section>

        <section id="product" className="landing-section landing-inner" aria-labelledby="product-title">
          <p className="eyebrow">Product</p>
          <h2 id="product-title">What AccessLayer does</h2>
          <ul className="pillars" role="list">
            {PILLARS.map(({ id, Icon, title, text }) => (
              <li key={id} className="pillar">
                <span className="pillar-icon" aria-hidden="true">
                  <Icon size={20} />
                </span>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section id="how" className="landing-section landing-band" aria-labelledby="how-title">
          <div className="landing-inner">
            <p className="eyebrow">How it works</p>
            <h2 id="how-title">How a document is processed</h2>
            <p className="section-lead">
              Each document is converted once into a Semantic IR, then rendered for whoever reads
              it. These are the stages shown while a document is processing.
            </p>
            <ol className="stages-grid" role="list">
              {STAGES.map(([title, text], i) => (
                <li key={title}>
                  <span className="stage-number" aria-hidden="true">
                    {i + 1}
                  </span>
                  <h3>{title}</h3>
                  <p>{text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="research" className="landing-section landing-inner" aria-labelledby="research-title">
          <div className="split">
            <div>
              <p className="eyebrow">Research</p>
              <h2 id="research-title">Evaluation with AccessBench</h2>
              <p>
                AccessBench is an open evaluation suite. It scores the pipeline against annotated
                documents, so a change that helps one paper and hurts another is caught.
              </p>
              <p className="hint">
                Automated scores never replace testing with people who use assistive technology.
              </p>
            </div>
            <ul className="checklist" role="list">
              <li>Reading-order accuracy</li>
              <li>Heading hierarchy correctness</li>
              <li>Table reconstruction fidelity</li>
              <li>Equation recovery and numbering</li>
              <li>Figure and caption pairing</li>
              <li>Processing time per document</li>
            </ul>
          </div>
        </section>

        <section id="developers" className="landing-section landing-band" aria-labelledby="developers-title">
          <div className="landing-inner split">
            <div>
              <p className="eyebrow">Developers</p>
              <h2 id="developers-title">For developers</h2>
              <p>
                Every node records its type, reading order, page and bounding box, how it was
                extracted and a confidence score. The reader, the Visual Explorer and the exports
                all use the same IR.
              </p>
              <ul className="endpoint-list" role="list">
                <li>
                  <code>POST /documents</code> upload
                </li>
                <li>
                  <code>GET /documents/{"{id}"}</code> status and the real processing stages
                </li>
                <li>
                  <code>GET /documents/{"{id}"}/semantic</code> the Semantic IR
                </li>
                <li>
                  <code>GET /documents/{"{id}"}/figures/{"{node}"}</code> a figure as itself
                </li>
              </ul>
            </div>
            <pre className="code-sample" aria-label="Example of a figure node in the Semantic IR">
              <code>{`{
  "id": "n42",
  "type": "figure",
  "number": "2",
  "caption": "Figure 2. Accuracy rises
              with training time.",
  "labels": ["0.2", "0.4", "Ours", "Baseline"],
  "source": [{ "page": 4,
    "bbox": { "x0": 72, "y0": 210,
              "x1": 480, "y1": 410 } }],
  "origin": "text_layer",
  "confidence": 0.8
}`}</code>
            </pre>
          </div>
        </section>

        <section className="landing-section landing-inner landing-cta" aria-labelledby="cta-title">
          <h2 id="cta-title">Try it with your own document</h2>
          <div className="hero-actions">
            <Link href="/workspace#upload" className="button">
              Upload a document
            </Link>
            <a className="button button-outline" href={REPOSITORY}>
              View the source
            </a>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-inner landing-bar">
          <Brand />
          <p>
            An experimental, open-source research project. Descriptions written by AI are
            labelled, and the original document is one click away.
          </p>
        </div>
      </footer>
    </div>
  );
}

const HERO_MATH =
  '<math display="block"><mrow><mover accent="true"><mi>x</mi><mo>^</mo></mover><mo>=</mo>' +
  "<mfrac><mrow><mi>x</mi><mo>−</mo><mi>μ</mi></mrow><msqrt><msup><mi>σ</mi><mn>2</mn></msup>" +
  "<mo>+</mo><mi>ϵ</mi></msqrt></mfrac></mrow></math>";

/**
 * Before and after: a cramped two-column PDF page becomes a structured,
 * readable document. Decorative; the figure's caption says what it shows.
 */
function HeroVisual() {
  return (
    <figure className="hero-visual" aria-labelledby="hero-visual-caption">
      <div className="hero-panels" aria-hidden="true">
        <div className="hv-pdf">
          <p className="hv-tag">Original PDF</p>
          <div className="hv-page">
            <div className="hv-title" />
            <div className="hv-cols">
              <div>
                {Array.from({ length: 9 }, (_, i) => (
                  <span key={i} className="hv-line" style={{ width: `${70 + ((i * 37) % 30)}%` }} />
                ))}
                <span className="hv-garbled">ˆx= x−µ√σ2+ǫ (3)</span>
                {Array.from({ length: 4 }, (_, i) => (
                  <span key={i} className="hv-line" style={{ width: `${60 + ((i * 23) % 35)}%` }} />
                ))}
              </div>
              <div>
                <svg viewBox="0 0 100 56" className="hv-chart">
                  <polyline points="4,50 20,38 36,40 52,26 68,22 84,12 96,8" />
                  <polyline points="4,52 20,46 36,44 52,40 68,38 84,36 96,34" />
                  <line x1="4" y1="54" x2="98" y2="54" />
                  <line x1="4" y1="4" x2="4" y2="54" />
                </svg>
                {Array.from({ length: 8 }, (_, i) => (
                  <span key={i} className="hv-line" style={{ width: `${65 + ((i * 29) % 33)}%` }} />
                ))}
              </div>
            </div>
          </div>
        </div>

        <ArrowRight className="hv-arrow" size={22} />

        <div className="hv-doc">
          <p className="hv-tag hv-tag-accent">Accessible document</p>
          <p className="hv-h">3. Results</p>
          <p className="hv-p">
            Accuracy rises with training time for both methods, and faster for ours.
          </p>
          {/* A fixed, hand-written equation (no user content). */}
          <div className="hv-eq" dangerouslySetInnerHTML={{ __html: HERO_MATH }} />
          <div className="hv-figure">
            <svg viewBox="0 0 100 44" className="hv-chart hv-chart-clean">
              <polyline points="4,40 20,30 36,31 52,20 68,16 84,8 96,5" />
              <polyline points="4,41 20,37 36,36 52,32 68,31 84,29 96,27" />
              <line x1="4" y1="42" x2="98" y2="42" />
              <line x1="4" y1="2" x2="4" y2="42" />
            </svg>
            <p>
              <b>Figure 2.</b> Accuracy rises with training time.
            </p>
            <p className="hv-chips">
              <span>Describe figure</span>
              <span>Explore structure</span>
            </p>
          </div>
          <table className="hv-table">
            <thead>
              <tr>
                <th>Method</th>
                <th>Accuracy</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Ours</td>
                <td>0.94</td>
              </tr>
              <tr>
                <td>Baseline</td>
                <td>0.91</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <figcaption id="hero-visual-caption" className="visually-hidden">
        Illustration: a cramped two-column PDF page, where an equation comes out as run-together
        text, becomes an accessible document with a heading, a typeset equation, a figure with its
        caption and actions, and a real table.
      </figcaption>
    </figure>
  );
}

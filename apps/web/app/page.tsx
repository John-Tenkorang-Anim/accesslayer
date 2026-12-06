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
    text: "Reading order, headings, lists, footnotes and references are recovered from the layout of the page and rebuilt as a typed Semantic IR, not scraped as raw text.",
  },
  {
    id: "visual-understanding",
    Icon: ScanSearch,
    title: "Visual understanding",
    text: "Figures are cut out as themselves (vector SVG or the original picture), with the words printed in them, where the text mentions them, and where they came from.",
  },
  {
    id: "personalized-reading",
    Icon: SlidersHorizontal,
    title: "Personalized reading",
    text: "Text size, spacing, fonts, colors, reading width, tables as lists, equations in words, read aloud. Chosen by you, saved for every document.",
  },
  {
    id: "accessibility-infrastructure",
    Icon: Accessibility,
    title: "Accessibility infrastructure",
    text: "Semantic HTML and MathML that screen readers navigate natively, keyboard access everywhere, and every piece linked back to its place on the original page.",
  },
  {
    id: "open-research",
    Icon: FlaskConical,
    title: "Open-source research",
    text: "AccessBench measures reading order, structure, tables and equations against annotated documents, so improvements are measured rather than claimed.",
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
            <p className="eyebrow">Open-source accessibility infrastructure</p>
            <h1 id="hero-title">Information without barriers.</h1>
            <p className="lead">
              Transform complex documents, images and academic content into accessible,
              interactive experiences powered by intelligent document understanding.
            </p>
            <div className="hero-actions">
              <Link href="/workspace#upload" className="button">
                Make a document accessible
                <ArrowRight size={18} aria-hidden="true" />
              </Link>
              <ExampleButton />
            </div>
            <p className="hint">
              Academic PDFs today; e-books and text files work too. Nothing is sent to an AI
              service unless you turn that on.
            </p>
          </div>
          <HeroVisual />
        </section>

        <section id="product" className="landing-section landing-inner" aria-labelledby="product-title">
          <p className="eyebrow">Product</p>
          <h2 id="product-title">Not another PDF chatbot. A layer between information and people.</h2>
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
            <h2 id="how-title">Compiled, not summarized.</h2>
            <p className="section-lead">
              A document is treated like source code: understood once, compiled into a Semantic
              Accessibility IR, then rendered for whoever reads it. These are the real stages you
              see while a document is processed; there are no made-up progress bars.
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
              <h2 id="research-title">Measured with AccessBench.</h2>
              <p>
                An open evaluation suite sits beside the product. It scores the pipeline against
                annotated documents, so a change that helps one paper and hurts another shows up.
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
              <h2 id="developers-title">One representation, many renderers.</h2>
              <p>
                Every node keeps its type, reading order, page and bounding box, how it was
                extracted and how sure the extraction is. The reader, the Visual Explorer and the
                exports all render the same IR.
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
          <h2 id="cta-title">Same knowledge. Fewer barriers.</h2>
          <div className="hero-actions">
            <Link href="/workspace#upload" className="button">
              Make a document accessible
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
            An experimental, open-source research project. AI-written descriptions are always
            labeled; the original is always one click away.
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

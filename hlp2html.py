#!/usr/bin/env python3
"""Convert HOL Light .hlp files to HTML."""

import json
import os
import re
import shutil
import sys
from pathlib import Path

# The static side of the browsable manual: index.html, its stylesheets and its
# script, copied verbatim into the output directory.  The generated pages, the
# entry data and the plain entry list join them there.
WEB_DIR = Path(__file__).resolve().parent / 'web'

# Maps HOL Light identifier names (as they appear in \DOC and \SEEALSO sections)
# to URL-safe HTML filenames. Not related to .hlp filenames on disk.
FILENAME_MAP = {
    "++": "DOT_joinparsers",
    "<?": "DOT_ltq",
    "|||": "DOT_orparser",
    ">>": "DOT_pipeparser",
    "|=>": "DOT_singlefun",
    "--": "DOT_upto",
    "|->": "DOT_valmod",
    "=?": "DOT_eqq",
    "insert'": "insert_prime",
    "mem'": "mem_prime",
    "subtract'": "subtract_prime",
    "union'": "union_prime",
    "unions'": "unions_prime",
    "ALPHA": "ALPHA_UPPERCASE",
    "CHOOSE": "CHOOSE_UPPERCASE",
    "CONJUNCTS": "CONJUNCTS_UPPERCASE",
    "EXISTS": "EXISTS_UPPERCASE",
    "HYP": "HYP_UPPERCASE",
    "INSTANTIATE": "INSTANTIATE_UPPERCASE",
    "INST": "INST_UPPERCASE",
    "MK_BINOP": "MK_BINOP_UPPERCASE",
    "MK_COMB": "MK_COMB_UPPERCASE",
    "MK_CONJ": "MK_CONJ_UPPERCASE",
    "MK_DISJ": "MK_DISJ_UPPERCASE",
    "MK_EXISTS": "MK_EXISTS_UPPERCASE",
    "MK_FORALL": "MK_FORALL_UPPERCASE",
    "REPEAT": "REPEAT_UPPERCASE",
    "index": "index-function",
}

# Sections of a .hlp file, in the order they are tried against a line.  No
# keyword is a prefix of another, so the order does not actually matter.
SECTION_KEYWORDS = (
    "DOC", "TYPE", "SYNOPSIS", "KEYWORDS", "LIBRARY", "DESCRIBE", "EXAMPLE",
    "FAILURE", "USES", "COMMENTS", "SEEALSO", "ENDDOC",
)

# index.html fetches an entry's page and shows it in its own middle pane, so
# each page wraps the entry proper in this DIV: that is what index.html lifts
# out, leaving behind the stylesheet link and the "go back" link.
ENTRY_DIV_OPEN = "<DIV class=ENTRY>"
ENTRY_DIV_CLOSE = "</DIV>"
ENTRY_DIV_SELECTOR = "div.ENTRY"


def name_to_html_filename(name):
    """Convert a HOL Light identifier to its HTML filename (without .html)."""
    mapped = FILENAME_MAP.get(name, name)
    if mapped.startswith('.'):
        mapped = 'DOT_' + mapped[1:]
    return mapped


def html_escape(text):
    """Escape &, <, > for HTML."""
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    return text


def process_inline_markup(text):
    """Process {braces} into SPAN markup, handling nested {{literal braces}}.

    No <> escaping is done here (matching the original ne editor which only
    escapes <> on the TYPE line). The & has already been escaped.
    Works on full multi-line text to handle braces spanning lines.
    """
    # First, protect double braces
    text = text.replace("{{", "\x00LBRACE\x00")
    text = text.replace("}}", "\x00RBRACE\x00")

    # Replace {content} with <SPAN CLASS=BRKT>content</SPAN>
    text = re.sub(r'\{([^}]*)\}', r'<SPAN CLASS=BRKT>\1</SPAN>', text, flags=re.DOTALL)

    # Restore literal braces
    text = text.replace("\x00LBRACE\x00", "{")
    text = text.replace("\x00RBRACE\x00", "}")
    return text


def process_em(text):
    r"""Process {\em text} into <i>text</i>.

    Called after brace→SPAN processing, so these are literal braces
    that survived (from {{ }} protection).
    """
    text = re.sub(r'\{\\em\s+([^}]*)\}', r'<i>\1</i>', text)
    return text


def process_latex_lists(text):
    """Process \\begin{itemize}/enumerate and \\item."""
    text = text.replace("\\begin{itemize}", "<ul>")
    text = text.replace("\\end{itemize}", "</ul>")
    text = text.replace("\\begin{enumerate}", "<ol>")
    text = text.replace("\\end{enumerate}", "</ol>")
    text = re.sub(r'\\item ', '<li> ', text)
    return text


def process_noindent(text):
    """Remove \\noindent."""
    return text.replace("\\noindent ", "")


def make_seealso_link(name):
    """Create an HTML link for a SEE ALSO reference."""
    name = name.strip()
    if not name:
        return ""
    html_name = name_to_html_filename(name)
    display = html_escape(name)
    return f'<A href="{html_name}.html">{display}</A>'


def check_braces(text, filename, section_name):
    """Warn about mismatched braces in non-example text."""
    # Remove double braces (they are literal/escaped)
    cleaned = text.replace("{{", "").replace("}}", "")
    # Remove example blocks (standalone { and } on their own lines)
    lines = cleaned.split('\n')
    filtered = []
    in_example = False
    for line in lines:
        if not in_example and line.rstrip() == '{':
            in_example = True
        elif in_example and line.rstrip() == '}':
            in_example = False
        elif not in_example:
            filtered.append(line)
    cleaned = '\n'.join(filtered)

    depth = 0
    for i, ch in enumerate(cleaned):
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth < 0:
                lineno = cleaned[:i].count('\n') + 1
                print(f"  WARNING: {filename}: unmatched '}}' in "
                      f"\\{section_name} (line {lineno})",
                      file=sys.stderr)
                return
    if depth > 0:
        print(f"  WARNING: {filename}: unmatched '{{' in "
              f"\\{section_name} ({depth} unclosed)",
              file=sys.stderr)


def parse_sections(hlp_content):
    """Split .hlp content into a list of (section name, raw text) pairs.

    \\DOC and \\TYPE keep the text that follows them on the same line; the
    other sections start empty and collect the lines up to the next section.
    """
    sections = []
    current_section = None
    current_lines = []

    for line in hlp_content.split('\n'):
        keyword = next((k for k in SECTION_KEYWORDS
                        if line.startswith('\\' + k)), None)
        if keyword is None:
            current_lines.append(line)
            continue
        if keyword != 'DOC' and current_section:
            sections.append((current_section, '\n'.join(current_lines)))
        if keyword == 'DOC':
            current_section = 'DOC'
            current_lines = [line[5:]]
        elif keyword == 'TYPE':
            current_section = 'TYPE'
            current_lines = [line[6:] if len(line) > 6 else '']
        elif keyword == 'ENDDOC':
            current_section = None
            current_lines = []
        else:
            current_section = keyword
            current_lines = []

    if current_section:
        sections.append((current_section, '\n'.join(current_lines)))

    return sections


def plain_text(text):
    """Reduce .hlp markup to one line of plain text, for the search index."""
    text = text.replace("{{", "\x00LBRACE\x00").replace("}}", "\x00RBRACE\x00")
    text = re.sub(r'\{\\em\s+([^}]*)\}', r'\1', text)
    text = re.sub(r'\{([^}]*)\}', r'\1', text, flags=re.DOTALL)
    text = text.replace("\x00LBRACE\x00", "{").replace("\x00RBRACE\x00", "}")
    text = text.replace("\\noindent ", "")
    return ' '.join(text.split())


def parse_seealso_names(content):
    """Extract the identifiers listed in a \\SEEALSO section."""
    names = []
    for part in re.split(r'[,\n]', content):
        name = part.strip().rstrip('.').strip()
        if name and name not in names:
            names.append(name)
    return names


def doc_metadata(hlp_content, base):
    """Collect what index.html needs to know about one .hlp file.

    ``base`` is the .hlp filename without its extension; the HTML page is
    named after it, while the displayed name comes from the \\DOC line.
    """
    name = base
    synopsis = ''
    seealso = []
    for section_name, content in parse_sections(hlp_content):
        if section_name == 'DOC' and content.strip():
            name = content.strip().split('\n')[0].strip()
        elif section_name == 'SYNOPSIS':
            synopsis = plain_text(content)
        elif section_name == 'SEEALSO':
            seealso = parse_seealso_names(content)
    return {
        'name': name,
        'file': name_to_html_filename(base),
        'synopsis': synopsis,
        'seealso': seealso,
    }


def convert_hlp_to_html(hlp_content, filename="<unknown>"):
    """Convert .hlp file content to HTML."""
    sections = parse_sections(hlp_content)

    # Build HTML output
    out = []
    out.append('<link rel = "stylesheet" href = "hollightref.css">')
    out.append('<A href="index.html">Go back to the list</A><BR><BR>')
    out.append(ENTRY_DIV_OPEN)

    for section_name, content in sections:
        if section_name == 'DOC':
            continue
        elif section_name == 'KEYWORDS':
            continue
        elif section_name == 'LIBRARY':
            continue
        elif section_name == 'TYPE':
            # TYPE content is like {NAME : type}
            # There may be trailing body text if no \DESCRIBE follows
            parts = content.strip().split('\n\n', 1)
            type_text = parts[0].strip()
            if type_text.startswith('{') and type_text.endswith('}'):
                type_text = type_text[1:-1]
            type_text = html_escape(type_text)
            out.append(f'<DIV class=TYPE><PRE>{type_text}</PRE></DIV>')
            out.append('<DL>')
            out.append('')
            # If there's body text after the type declaration, emit it
            if len(parts) > 1 and parts[1].strip():
                trailing = parts[1]
                trailing = trailing.replace("&", "&amp;")
                trailing = process_inline_markup(trailing)
                trailing = process_noindent(trailing)
                trailing = process_latex_lists(trailing)
                trailing = process_em(trailing)
                out.append(trailing)
        elif section_name == 'SEEALSO':
            out.append('<P><DT><SPAN CLASS=FIELD-NAME>SEE ALSO</SPAN><DD>')
            # Process each line, replacing each name with its link
            # while preserving the original line structure
            for sa_line in content.split('\n'):
                if not sa_line.strip():
                    continue
                # Split line by comma, keeping structure
                # Each token is "name" possibly with trailing period/comma
                parts = re.split(r'(,\s*)', sa_line)
                result_parts = []
                for part in parts:
                    # If it's a separator, keep it
                    if re.match(r'^,\s*$', part):
                        result_parts.append(part)
                        continue
                    # Strip trailing period
                    stripped = part.strip().rstrip('.')
                    has_dot = part.strip().endswith('.')
                    if stripped:
                        link = make_seealso_link(stripped)
                        result_parts.append(link + ('.' if has_dot else ''))
                    else:
                        result_parts.append(part)
                out.append(''.join(result_parts))
            out.append('')
        else:
            section_labels = {
                'SYNOPSIS': 'SYNOPSIS',
                'DESCRIBE': 'DESCRIPTION',
                'EXAMPLE': 'EXAMPLE',
                'FAILURE': 'FAILURE CONDITIONS',
                'USES': 'USES',
                'COMMENTS': 'COMMENTS',
            }
            label = section_labels.get(section_name, section_name)
            out.append(f'<P><DT><SPAN CLASS=FIELD-NAME>{label}</SPAN><DD>')

            # Check for mismatched braces in the raw content
            check_braces(content, filename, section_name)

            # Process the content following the original .escript order:
            # 1. Escape & globally
            text = content.replace("&", "&amp;")

            # 2. Handle example blocks (standalone { on its own line)
            #    Split into segments: example vs non-example
            segments = []
            current_lines = []
            in_example = False
            for line in text.split('\n'):
                if not in_example and line.rstrip() == '{':
                    # Flush non-example lines
                    if current_lines:
                        segments.append(('text', '\n'.join(current_lines)))
                        current_lines = []
                    in_example = True
                    current_lines.append('<DIV class=XMPL><PRE>')
                elif in_example and line.rstrip() == '}':
                    current_lines.append('</PRE></DIV>')
                    segments.append(('example', '\n'.join(current_lines)))
                    current_lines = []
                    in_example = False
                elif in_example:
                    # In examples: & already escaped, {{ }} → { }
                    line = line.replace("{{", "{").replace("}}", "}")
                    current_lines.append(line)
                else:
                    current_lines.append(line)
            if current_lines:
                segments.append(('text', '\n'.join(current_lines)))

            # 3. Process non-example segments
            result_parts = []
            for seg_type, seg_text in segments:
                if seg_type == 'example':
                    result_parts.append(seg_text)
                else:
                    # Inline brace markup (handles multi-line spans)
                    seg_text = process_inline_markup(seg_text)
                    # Process \noindent
                    seg_text = process_noindent(seg_text)
                    # Process LaTeX lists (after brace restoration)
                    seg_text = process_latex_lists(seg_text)
                    # Process {\em ...} → <i>...</i>
                    seg_text = process_em(seg_text)
                    result_parts.append(seg_text)

            out.append('\n'.join(result_parts))

    out.append('')
    out.append('</DL>')
    out.append(ENTRY_DIV_CLOSE)
    return '\n'.join(out) + '\n'


def collect_entries(help_dir):
    """Read every .hlp file in help_dir and return its metadata, in index order.

    The order is case-insensitive by filename, and deliberately computed here
    rather than shelled out to `sort -f`, whose ordering of names differing
    only in punctuation (ABS versus ABS_CONV) depends on the build machine's
    locale.
    """
    hlp_files = sorted((f for f in os.listdir(help_dir) if f.endswith('.hlp')),
                       key=lambda f: (f.lower(), f))

    entries = []
    for f in hlp_files:
        with open(os.path.join(help_dir, f), 'r') as fh:
            entries.append(doc_metadata(fh.read(), f[:-4]))
    return entries


def warn_about_dangling_seealso(entries):
    """Warn about SEE ALSO references that no entry provides a page for."""
    known = {e['file'] for e in entries}
    dangling = {}
    for e in entries:
        for name in e['seealso']:
            if name_to_html_filename(name) not in known:
                dangling.setdefault(name, []).append(e['name'])
    for name in sorted(dangling):
        print(f"  WARNING: \\SEEALSO of {', '.join(dangling[name])} "
              f"names {name}, which has no entry", file=sys.stderr)


def write_entries_js(entries, output_file):
    """Write entries.js, the entry data that web/manual.js searches.

    A .js file rather than JSON so that index.html can pick it up with a
    <SCRIPT src>, which browsers allow even over a file:// URL.
    """
    payload = {
        # The name-to-filename map, so the page can resolve a SEE ALSO name
        # to its page the same way this script does.
        'filemap': FILENAME_MAP,
        # [displayed name, page basename, synopsis, SEE ALSO names]
        'entries': [[e['name'], e['file'], e['synopsis'], e['seealso']]
                    for e in entries],
    }
    with open(output_file, 'w') as fh:
        fh.write('/* Generated by hlp2html.py from the .hlp files.'
                 '  Do not edit. */\n')
        fh.write('window.HOL_LIGHT_ENTRIES = ')
        # ensure_ascii keeps the file plain ASCII, so it needs no charset of
        # its own to be read the same way everywhere.
        json.dump(payload, fh, separators=(',', ':'), sort_keys=True)
        fh.write(';\n')


def write_entry_list(entries, output_file):
    """Write all.html: the plain list of every entry.

    This is what index.html used to be, kept for browsers without JavaScript
    and for anything crawling the manual.
    """
    out = ['<link rel = "stylesheet" href = "hollightref.css">',
           '<title>All entries - HOL Light reference manual</title>',
           '<A href="index.html">Go to the searchable manual</A><BR><BR>',
           '<ul>']
    out += [f'<li> <a href="{e["file"]}.html">{html_escape(e["name"])}</a>'
            for e in entries]
    out += ['</ul>', '']

    with open(output_file, 'w') as fh:
        fh.write('\n'.join(out))


def check_entry_selector():
    """Warn if web/manual.js has stopped looking for the DIV we write.

    The two only agree by convention, and a mismatch would leave index.html
    unable to show any entry at all, so say so loudly at build time.
    """
    manual_js = WEB_DIR / 'manual.js'
    if f"'{ENTRY_DIV_SELECTOR}'" not in manual_js.read_text():
        print(f"  WARNING: {WEB_DIR.name}/{manual_js.name} does not select "
              f"{ENTRY_DIV_SELECTOR}, so index.html will not be able to show "
              f"an entry", file=sys.stderr)


def copy_web_assets(output_dir):
    """Copy the static files of the browsable manual into output_dir.

    Everything in web/ is copied verbatim and nothing in there is generated,
    which is what lets .github/workflows/publish.yml compare the two and
    refuse to publish built output that these files have moved on from.
    """
    for src in sorted(WEB_DIR.iterdir()):
        if src.is_file() and not src.name.startswith('.'):
            shutil.copyfile(src, os.path.join(output_dir, src.name))
            print(f"Copying {src.name}")


def build_front_page(help_dir, output_dir):
    """Build everything the manual needs beyond the individual entry pages."""
    entries = collect_entries(help_dir)
    warn_about_dangling_seealso(entries)
    check_entry_selector()
    write_entries_js(entries, os.path.join(output_dir, 'entries.js'))
    write_entry_list(entries, os.path.join(output_dir, 'all.html'))
    copy_web_assets(output_dir)


def main():
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} <help_dir> <output_dir>")
        sys.exit(1)

    help_dir = sys.argv[1]
    output_dir = sys.argv[2]

    os.makedirs(output_dir, exist_ok=True)

    # Convert all .hlp files
    hlp_files = sorted(os.listdir(help_dir))
    for f in hlp_files:
        if not f.endswith('.hlp'):
            continue
        hlp_path = os.path.join(help_dir, f)
        base = f[:-4]
        html_name = name_to_html_filename(base)
        out_path = os.path.join(output_dir, html_name + '.html')

        with open(hlp_path, 'r') as fh:
            content = fh.read()

        html = convert_hlp_to_html(content, f)

        with open(out_path, 'w') as fh:
            fh.write(html)

        print(f"Making HTML for {f}")

    # Generate index
    print("Making HTML for the index...")
    build_front_page(help_dir, output_dir)


if __name__ == '__main__':
    main()

# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

'''Measure aletheia-law on hash-pinned, born-digital appellate briefs.

The author-created Table of Authorities supplies a curated authority reference set.
PDFs stay outside git; corpus.tsv records their official URLs and sha256 hashes.
This script does not call runtime a saving: without a human baseline, time saved is
not measured.
'''

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aletheia import AGREE, Ledger
from verticals.law.citations import Authority, extract_authorities, join_pdf_pages
from verticals.law.retrieval import TOKEN_ENV, CourtListener
from verticals.law.standing import check_brief, names_agree

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = ROOT / 'benchmarks' / 'law' / 'corpus.tsv'
DEFAULT_PAGES = ROOT / 'benchmarks' / 'law' / 'body_pages.tsv'
DEFAULT_PDF_DIR = Path(tempfile.gettempdir()) / 'aletheia-law-benchmark'


@dataclass(frozen=True)
class ExpectedAuthority:
    name: str
    cite: str


@dataclass(frozen=True)
class BriefSpec:
    id: str
    filename: str
    toa_pages: tuple[int, ...]
    body_pages: tuple[int, ...]
    sha256: str
    source_url: str
    expected: tuple[ExpectedAuthority, ...]


def page_range(value: str) -> tuple[int, ...]:
    pages = []
    for part in value.split(','):
        ends = [int(item) for item in part.strip().split('-', 1)]
        pages.extend(range(ends[0], ends[-1] + 1))
    return tuple(pages)


def load_corpus(corpus_path: Path = DEFAULT_CORPUS,
                pages_path: Path = DEFAULT_PAGES) -> list[BriefSpec]:
    with pages_path.open(encoding='utf-8', newline='') as handle:
        body_pages = {row['id']: page_range(row['body_pages'])
                      for row in csv.DictReader(handle, delimiter='\t')}
    specs = []
    with corpus_path.open(encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle, delimiter='\t'):
            expected = []
            for item in row['expected_authorities'].split(';;'):
                name, cite = item.split('|||', 1)
                expected.append(ExpectedAuthority(name, cite))
            specs.append(BriefSpec(
                id=row['id'], filename=row['filename'],
                toa_pages=page_range(row['toa_pages']),
                body_pages=body_pages[row['id']], sha256=row['sha256'].lower(),
                source_url=row['source_url'], expected=tuple(expected),
            ))
    return specs


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def acquire(spec: BriefSpec, pdf_dir: Path, download: bool) -> Path:
    path = pdf_dir / spec.filename
    if not path.exists() and download:
        pdf_dir.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(
            spec.source_url, headers={'User-Agent': 'aletheia-law-benchmark/0.1'})
        with urllib.request.urlopen(request, timeout=90) as response:
            path.write_bytes(response.read())
    if not path.exists():
        raise FileNotFoundError(f'{path} missing; use --download or --pdf-dir')
    actual = file_sha256(path)
    if actual != spec.sha256:
        raise ValueError(f'{path.name}: sha256 mismatch; expected {spec.sha256}, got {actual}')
    return path


def pdf_pages(path: Path) -> list[str]:
    return [(page.extract_text() or '') for page in PdfReader(path).pages]


def selected_text(pages: list[str], indexes: tuple[int, ...]) -> str:
    missing = [index for index in indexes if index >= len(pages)]
    if missing:
        raise ValueError(f'page indexes outside PDF: {missing}')
    return join_pdf_pages(pages[index] for index in indexes)


def authority_matches(expected: ExpectedAuthority, actual: Authority) -> bool:
    if expected.cite in actual.cites:
        return True
    return names_agree(expected.name, actual.case_name) is True


def extraction_result(spec: BriefSpec, body: str, toa: str) -> dict:
    _, actual = extract_authorities(body)
    found, missed = [], []
    for expected in spec.expected:
        target = found if any(authority_matches(expected, item) for item in actual) else missed
        target.append({'name': expected.name, 'cite': expected.cite})
    _, toa_authorities = extract_authorities(toa)
    proxy_expected = {}
    for authority in toa_authorities:
        proxy_expected.setdefault(authority.cites[0], authority)
    proxy_missed = []
    for expected in proxy_expected.values():
        if not any(expected.cites[0] in item.cites
                   or names_agree(expected.case_name, item.case_name) is True
                   for item in actual):
            proxy_missed.append({
                'name': expected.case_name, 'cite': expected.cites[0]})
    proxy_found = len(proxy_expected) - len(proxy_missed)
    return {
        'expected': len(spec.expected), 'found': len(found),
        'recall': len(found) / len(spec.expected) if spec.expected else None,
        'missed': missed, 'extracted_full_authorities': len(actual),
        'toa_proxy': {
            'expected': len(proxy_expected), 'found': proxy_found,
            'recall': (proxy_found / len(proxy_expected)
                       if proxy_expected else None),
            'missed': proxy_missed,
            'warning': 'same parser transcribes the TOA; this is a coverage proxy, not independent ground truth',
        },
    }


def mutate_citation(cite: str) -> str:
    match = re.search(r'(\d+)(?!.*\d)', cite)
    if match is None:
        return cite + ' 1'
    changed = str(int(match.group(1)) + 1)
    return cite[:match.start()] + changed + cite[match.end():]


def mutation_text(specs: list[BriefSpec]) -> tuple[str, int]:
    lines = []
    seen = set()
    for spec in specs:
        for authority in spec.expected:
            cite = mutate_citation(authority.cite)
            if cite in seen:
                continue
            seen.add(cite)
            lines.append(f'{authority.name}, {cite} (2099).')
    return '\n'.join(lines), len(lines)


def online_metrics(bodies: list[tuple[BriefSpec, str]], token: str) -> dict:
    client = CourtListener(token=token)
    statuses = {}
    per_document = []
    total = reviewed = 0
    started = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmp:
        for spec, body in bodies:
            ledger = Ledger(Path(tmp) / f'{spec.id}.jsonl')
            _, results, _ = check_brief(
                body, ledger, client, check_quotes=False)
            total += len(results)
            document_reviewed = sum(result.status != AGREE for result in results)
            reviewed += document_reviewed
            document_statuses = {}
            for result in results:
                statuses[result.status] = statuses.get(result.status, 0) + 1
                document_statuses[result.status] = document_statuses.get(result.status, 0) + 1
            per_document.append({
                'id': spec.id, 'authorities_checked': len(results),
                'statuses': document_statuses,
                'manual_review_rate': (document_reviewed / len(results)
                                       if results else None),
            })
            print(f'checked {spec.id}: {len(results)} authorities',
                  file=sys.stderr, flush=True)

        text, intended = mutation_text([spec for spec, _ in bodies])
        ledger = Ledger(Path(tmp) / 'mutations.jsonl')
        _, mutations, _ = check_brief(
            text, ledger, client, check_quotes=False)
        print(f'checked adversarial mutations: {len(mutations)} parsed',
              file=sys.stderr, flush=True)

    false_verifications = sum(result.status == AGREE for result in mutations)
    return {
        'natural_authorities_checked': total,
        'natural_statuses': statuses,
        'per_document': per_document,
        'manual_review_count': reviewed,
        'manual_review_rate': reviewed / total if total else None,
        'adversarial_mutations_intended': intended,
        'adversarial_mutations_parsed': len(mutations),
        'adversarial_mutation_parse_rate': len(mutations) / intended if intended else None,
        'false_verifications': false_verifications,
        'false_verification_rate': (false_verifications / len(mutations)
                                    if mutations else None),
        'citation_check_runtime_seconds': round(time.perf_counter() - started, 3),
    }


def run(pdf_dir: Path, download: bool = False,
        online: bool = False) -> dict:
    specs = load_corpus()
    documents = []
    bodies = []
    started = time.perf_counter()
    for spec in specs:
        path = acquire(spec, pdf_dir, download)
        pages = pdf_pages(path)
        body = selected_text(pages, spec.body_pages)
        toa = selected_text(pages, spec.toa_pages)
        bodies.append((spec, body))
        documents.append({
            'id': spec.id, 'source_url': spec.source_url,
            'sha256': spec.sha256, 'pages': len(pages),
            'body_pages': list(spec.body_pages),
            'extraction': extraction_result(spec, body, toa),
        })

    expected = sum(item['extraction']['expected'] for item in documents)
    found = sum(item['extraction']['found'] for item in documents)
    proxy_expected = sum(item['extraction']['toa_proxy']['expected'] for item in documents)
    proxy_found = sum(item['extraction']['toa_proxy']['found'] for item in documents)
    report = {
        'protocol': {
            'corpus': 'five hash-pinned born-digital appellate briefs',
            'ground_truth': '41 human-curated sentinels plus a parser-derived full-TOA proxy',
            'selection_warning': 'sentinels were chosen after document inspection and are regression targets, not an unbiased recall sample',
            'quote_precision': None,
            'quote_precision_reason': 'no independent quote-attribution labels yet',
            'time_saved': None,
            'time_saved_reason': 'requires a human review baseline; runtime is not time saved',
        },
        'documents': documents,
        'aggregate': {
            'briefs': len(documents), 'expected_authorities': expected,
            'found_authorities': found,
            'extraction_recall': found / expected if expected else None,
            'toa_proxy_expected': proxy_expected,
            'toa_proxy_found': proxy_found,
            'toa_proxy_recall': proxy_found / proxy_expected if proxy_expected else None,
            'offline_runtime_seconds': round(time.perf_counter() - started, 3),
        },
        'online': None,
    }
    if online:
        token = os.environ.get(TOKEN_ENV)
        if not token:
            raise RuntimeError(f'--online requires {TOKEN_ENV}')
        report['online'] = online_metrics(bodies, token)
    online_result = report['online']
    report['product_gates'] = {
        'extraction_proxy_at_least_99_percent': report['aggregate']['toa_proxy_recall'] >= 0.99,
        'zero_false_verifications_and_95_percent_mutation_coverage': (
            online_result['false_verifications'] == 0
            and online_result['adversarial_mutation_parse_rate'] >= 0.95
        ) if online_result else None,
        'manual_review_at_most_15_percent': (
            online_result['manual_review_rate'] <= 0.15
        ) if online_result else None,
        'citation_runtime_at_most_60_seconds': (
            online_result['citation_check_runtime_seconds'] <= 60
        ) if online_result else None,
        'quote_precision_at_least_99_percent': None,
        'positive_human_time_saved': None,
    }
    measured = [value for value in report['product_gates'].values()
                if value is not None]
    report['product_ready'] = bool(measured) and all(measured) \
        and all(value is not None for value in report['product_gates'].values())
    return report


def main() -> None:
    parser = argparse.ArgumentParser(prog='benchmark_law')
    parser.add_argument('--pdf-dir', type=Path, default=DEFAULT_PDF_DIR)
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--online', action='store_true')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    report = run(args.pdf_dir, download=args.download, online=args.online)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.out:
        args.out.write_text(rendered + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

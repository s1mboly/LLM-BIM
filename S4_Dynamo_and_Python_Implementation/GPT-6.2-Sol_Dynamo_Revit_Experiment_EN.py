# -*- coding: utf-8 -*-
"""
Dynamo CPython3 / Revit
GPT -> parameter parse -> BIM -> PNG -> CSV

IN[0] CSV absolute path: BIM_270_tasks_input_EN.csv
IN[1] Zero-based starting row, e.g. 0
IN[2] Batch size, start with 1
IN[3] Integrated log CSV absolute path
IN[4] Screenshots output directory
IN[5] OpenAI API key, optional if OPENAI_API_KEY exists

Use Dynamo MANUAL mode in a dedicated empty Revit test project.
English translation for supplementary materials and reference.
The original Chinese prompt fingerprint is 76710b98731b1ce5.
This adaptation uses an English prompt, input CSV headers and output parser;
it is not the exact script used to produce historical Chinese-input results.
The configuration and BIM logic of the supplied GPT script are preserved.
The supplied source uses the OpenAI endpoint and requests medium reasoning
effort; these settings should not be assumed to describe earlier API-relay
logs unless independently verified.
Each run is an independent API request.
Each BIM model is rolled back after image export.
"""

import clr
import os
import csv
import glob
import time
import math
import re
import json
import hashlib
import datetime
import urllib.request
import urllib.error

clr.AddReference('RevitAPI')
clr.AddReference('RevitServices')
clr.AddReference('System.Drawing')

from Autodesk.Revit.DB import (
    FilteredElementCollector, WallType, WallKind, FloorType,
    FamilySymbol, BuiltInCategory, BuiltInParameter,
    Level, Wall, Floor, Line, XYZ, CurveLoop,
    Transaction, TransactionGroup, ElementId,
    ViewFamilyType, ViewFamily, View3D,
    ViewOrientation3D, BoundingBoxXYZ,
    ImageExportOptions, ExportRange, ImageFileType,
    ZoomFitType, FitDirectionType, ImageResolution,
    DisplayStyle, TransactionStatus
)

from Autodesk.Revit.DB.Structure import StructuralType
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
from System.Collections.Generic import List
from System.Drawing import (
    Image, Graphics, Font, SolidBrush,
    Color, RectangleF
)


# ============================================================
# 01. Dynamo inputs
# ============================================================

doc = DocumentManager.Instance.CurrentDBDocument

csv_path = (
    str(IN[0]).strip()
    if len(IN) > 0 and IN[0]
    else ''
)

start = (
    int(IN[1])
    if len(IN) > 1 and IN[1] is not None
    else 0
)

batch = (
    int(IN[2])
    if len(IN) > 2 and IN[2] is not None
    else 1
)

folder = os.path.dirname(csv_path)

log_path = (
    str(IN[3]).strip()
    if len(IN) > 3 and IN[3]
    else os.path.join(
        folder,
        'integrated_end_to_end_log_gpt.csv'
    )
)

shot_dir = (
    str(IN[4]).strip()
    if len(IN) > 4 and IN[4]
    else os.path.join(
        folder,
        'integrated_png_gpt'
    )
)


# ============================================================
# 02. GPT API configuration
# ============================================================

KEY = (
    os.environ.get('OPENAI_API_KEY') or ''
).strip()

if not KEY and len(IN) > 5 and IN[5]:
    KEY = str(IN[5]).strip()

MODEL = 'gpt-6.2-sol'

PROVIDER = 'OpenAI'

# These two values are for logging only.
# They are NOT sent to the GPT API.
TEMPERATURE = 'N/A'
TOP_P = 'N/A'

ENABLE_THINKING = True

REASONING_EFFORT = 'medium'

API_TIMEOUT = 300

API_ENDPOINT = (
    'https://api.openai.com/v1/chat/completions'
)

# Revit internal units: feet.
FT = 1.0 / 0.3048


# ============================================================
# 03. English translation of the original fixed prompt
# ============================================================

PROMPT = 'You are a professional architect and an expert in parametric building modeling, familiar with building massing design, fundamental geometric relationships, and building area calculations.\n\nTask Requirements:\nBased on the following natural language architectural design requirements, extract and generate building geometric parameters that can be directly used for parametric modeling.\n\nParameter Generation Rules:\n1. The building shall have a regular rectangular floor plan. The output parameters shall include length, width, story height, number of stories, and functional zoning.\n2. Prioritize compliance with explicitly specified numerical values, ranges, upper limits, lower limits, negative constraints, and proportional relationships in the design requirements. Do not arbitrarily modify or disregard them.\n3. Parameters that are not explicitly specified may be reasonably inferred, provided that the known conditions are satisfied and no explicit constraints are violated.\n4. The total building floor area shall be calculated as “length × width × number of stories,” and the total building height shall be calculated as “story height × number of stories.”\n5. When the design requirements include area, height, or proportional constraints, ensure that the output parameters satisfy the corresponding numerical and logical relationships.\n6. Length, width, and story height shall be expressed in meters, with numerical values represented as integers or rounded to one decimal place. The number of stories must be a positive integer.\n7. Functional zoning shall be consistent with the number of stories and the functional requirements specified by the user. No floor exceeding the total number of stories shall be included.\n8. Check the completeness and logical consistency of the parameters before generating the output. Do not output the verification process.\n\nOutput Format Requirements:\nStrictly follow the output format below:\nLength: X m, Width: X m, Story Height: X m, Number of Stories: X, Functional Zoning: First Floor – Retail, Second Floor – Office, Third Floor – Office\n\nOutput only the five parameters specified above. Do not include headings, explanations, calculation procedures, Markdown symbols, or any other descriptive text.\n\nArchitectural Design Requirements:\n{task}'

PROMPT_HASH = hashlib.sha256(
    PROMPT.encode('utf-8')
).hexdigest()[:16]

# Strict parsing rule adapted to the English five-field format.
PATTERN = re.compile(
    '^Length: ([0-9]+(?:\\.[0-9])?) m, '
    'Width: ([0-9]+(?:\\.[0-9])?) m, '
    'Story Height: ([0-9]+(?:\\.[0-9])?) m, '
    'Number of Stories: ([1-9][0-9]*), '
    'Functional Zoning: (.+)$'
)


# ============================================================
# 04. CSV log fields
# ============================================================

FIELDS = [

    # Task information
    'Task ID',
    'Repeat',
    'Input Row Number',
    'Category',
    'Complexity',
    'Natural Language Architectural Design Task',

    # LLM output
    'Raw LLM Output',
    'API Status',
    'API Error',
    'Parsing Status',

    # Building parameters
    'Length (m)',
    'Width (m)',
    'Story Height (m)',
    'Number of Stories',
    'Functional Zoning',
    'Calculated Total Floor Area (m²)',

    # Model configuration
    'Response Time (s)',
    'Model Name',
    'Returned Model Name',
    'API Provider',
    'API Endpoint',
    'Temperature',
    'Top_p',
    'Thinking Mode',
    'Reasoning_effort',
    'Reasoning Content Returned',
    'Prompt Fingerprint',
    'Timestamp',

    # API telemetry
    'Input Tokens',
    'Output Tokens',
    'Total Tokens',
    'Reasoning Tokens',
    'Output Character Count',
    'Finish Reason',
    'API Request ID',
    'API Retry Count',
    'Parsing Retry Count',

    # BIM generation
    'Modeling Status',
    'Model Verification',
    'Screenshot Status',
    'Screenshot File',

    # Geometry verification
    'Expected Total Height (m)',
    'Actual Total Height (m)',
    'Expected Number of Levels',
    'Actual Number of Levels',
    'Expected Number of Walls',
    'Actual Number of Walls',
    'Expected Number of Floors',
    'Actual Number of Floors',
    'Number of Roof Panels',
    'Number of Windows',

    # Time and errors
    'Modeling Time (s)',
    'Total Elapsed Time (s)',
    'Failure Stage',
    'Error Message',
    'Screenshot Error',
    'Rollback Status'
]


# ============================================================
# 05. GPT API call
# ============================================================

def call_llm(task):

    metadata = {
        'Returned Model Name': '',
        'Input Tokens': '',
        'Output Tokens': '',
        'Total Tokens': '',
        'Reasoning Tokens': '',
        'Output Character Count': 0,
        'Finish Reason': '',
        'API Request ID': '',
        'Reasoning Content Returned': 'Not exposed by API',
        'API Retry Count': 0,
        'Parsing Retry Count': 0
    }

    # Preserve the original message role and use the English prompt.
    #
    # GPT reasoning configuration does not receive
    # temperature, top_p or enable_thinking.

    payload = {

        'model': MODEL,

        'messages': [
            {
                'role': 'user',
                'content': PROMPT.format(task=task)
            }
        ],

        'reasoning_effort': REASONING_EFFORT,

        'stream': False
    }

    body = json.dumps(
        payload,
        ensure_ascii=False
    ).encode('utf-8')

    req = urllib.request.Request(

        API_ENDPOINT,

        data=body,

        method='POST',

        headers={
            'Authorization': 'Bearer ' + KEY,
            'Content-Type': 'application/json'
        }
    )

    start_time = time.perf_counter()

    answer = ''

    try:

        with urllib.request.urlopen(

            req,

            timeout=API_TIMEOUT

        ) as resp:

            response = json.loads(
                resp.read().decode('utf-8')
            )

            request_id = resp.headers.get(
                'x-request-id',
                ''
            )

        metadata['Returned Model Name'] = (
            response.get('model', '')
        )

        metadata['API Request ID'] = (
            request_id
            or response.get('id', '')
        )

        usage = response.get('usage') or {}

        metadata['Input Tokens'] = (
            usage.get('prompt_tokens', '')
        )

        metadata['Output Tokens'] = (
            usage.get('completion_tokens', '')
        )

        metadata['Total Tokens'] = (
            usage.get('total_tokens', '')
        )

        completion_details = (
            usage.get('completion_tokens_details')
            or {}
        )

        metadata['Reasoning Tokens'] = (
            completion_details.get(
                'reasoning_tokens',
                ''
            )
        )

        choices = response.get('choices') or []

        if not choices:

            raise RuntimeError(
                'GPT returned no choices'
            )

        choice = choices[0]

        message = choice.get('message') or {}

        metadata['Finish Reason'] = (
            choice.get('finish_reason', '')
        )

        # Preserve the original response text.
        # Whitespace is removed only during parsing.

        answer = message.get('content') or ''

        if not isinstance(answer, str):

            answer = ''

            raise RuntimeError(
                'GPT returned non-text content'
            )

        metadata['Output Character Count'] = len(answer)

        latency = round(
            time.perf_counter() - start_time,
            3
        )

        # A successful API response may contain an empty
        # output or refusal. Preserve it as a model-output
        # failure rather than an HTTP transport failure.

        return answer, latency, '', metadata

    except urllib.error.HTTPError as e:

        try:

            metadata['API Request ID'] = (
                e.headers.get('x-request-id', '')
                if e.headers else ''
            )

            detail = e.read().decode(
                'utf-8',
                errors='replace'
            )

            if KEY:

                detail = detail.replace(
                    KEY,
                    '[REDACTED]'
                )

        except Exception:

            detail = ''

        error = (

            'HTTP {}: {}'.format(

                e.code,

                detail
            )

        )[:1000]

        return (

            answer,

            round(
                time.perf_counter() - start_time,
                3
            ),

            error,

            metadata
        )

    except Exception as e:

        msg = str(e)

        if KEY:

            msg = msg.replace(
                KEY,
                '[REDACTED]'
            )

        error = (

            '{}: {}'.format(

                type(e).__name__,

                msg
            )

        )[:1000]

        return (

            answer,

            round(
                time.perf_counter() - start_time,
                3
            ),

            error,

            metadata
        )


# ============================================================
# 06. Parameter parsing
# ============================================================

def parse_response(answer):

    # Enforce the strict English five-field format.
    # No automatic correction or independent solving.

    m = PATTERN.fullmatch(
        answer.strip()
    )

    if not m:

        return {
            'Parsing Status': 'Format Mismatch'
        }

    length, width, h = map(
        float,
        m.group(1, 2, 3)
    )

    floors = int(m.group(4))

    if min(length, width, h) <= 0:

        return {
            'Parsing Status': 'Invalid Dimensions'
        }

    return {

        'Parsing Status': 'Format Passed',

        'Length (m)': length,

        'Width (m)': width,

        'Story Height (m)': h,

        'Number of Stories': floors,

        'Functional Zoning': m.group(5),

        'Calculated Total Floor Area (m²)': round(

            length * width * floors,

            4
        )
    }


# ============================================================
# 07. Base experiment record
# ============================================================

def base_record(row, i):

    record = {

        'Task ID': row.get('Task ID', ''),

        'Repeat': row.get('Repeat', ''),

        'Input Row Number': i,

        'Category': row.get('Category', ''),

        'Complexity': row.get('Complexity', ''),

        'Natural Language Architectural Design Task': row.get(
            'Natural Language Architectural Design Task',
            ''
        ),

        'Raw LLM Output': row.get(
            'Raw LLM Output',
            ''
        ),

        'API Status': row.get('API Status', ''),

        'API Error': row.get('API Error', ''),

        'Parsing Status': row.get('Parsing Status', ''),

        'Length (m)': row.get('Length (m)', ''),

        'Width (m)': row.get('Width (m)', ''),

        'Story Height (m)': row.get('Story Height (m)', ''),

        'Number of Stories': row.get('Number of Stories', ''),

        'Functional Zoning': row.get('Functional Zoning', ''),

        'Calculated Total Floor Area (m²)': row.get(
            'Calculated Total Floor Area (m²)',
            ''
        ),

        'Response Time (s)': row.get(
            'Response Time (s)',
            ''
        ),

        'Model Name': MODEL,

        'Returned Model Name': row.get(
            'Returned Model Name',
            ''
        ),

        'API Provider': PROVIDER,

        'API Endpoint': API_ENDPOINT,

        'Temperature': TEMPERATURE,

        'Top_p': TOP_P,

        'Thinking Mode': (
            'Enabled'
            if ENABLE_THINKING
            else 'Disabled'
        ),

        'Reasoning_effort': REASONING_EFFORT,

        'Reasoning Content Returned': row.get(
            'Reasoning Content Returned',
            ''
        ),

        'Prompt Fingerprint': PROMPT_HASH,

        'Timestamp': row.get('Timestamp', ''),

        'Input Tokens': row.get('Input Tokens', ''),

        'Output Tokens': row.get('Output Tokens', ''),

        'Total Tokens': row.get('Total Tokens', ''),

        'Reasoning Tokens': row.get('Reasoning Tokens', ''),

        'Output Character Count': row.get('Output Character Count', 0),

        'Finish Reason': row.get('Finish Reason', ''),

        'API Request ID': row.get('API Request ID', ''),

        'API Retry Count': row.get('API Retry Count', 0),

        'Parsing Retry Count': row.get('Parsing Retry Count', 0),

        'Modeling Status': 'Not Executed',

        'Model Verification': 'Not Executed',

        'Screenshot Status': 'Not Executed',

        'Screenshot File': '',

        'Actual Number of Levels': 0,

        'Actual Number of Walls': 0,

        'Actual Number of Floors': 0,

        'Number of Roof Panels': 0,

        'Number of Windows': 0,

        'Modeling Time (s)': 0,

        'Total Elapsed Time (s)': 0,

        'Failure Stage': '',

        'Error Message': '',

        'Screenshot Error': '',

        'Rollback Status': 'Not Executed'
    }

    return record


# ============================================================
# 08. Save CSV record
# ============================================================

def save_record(record):

    already = (

        os.path.isfile(log_path)

        and os.path.getsize(log_path) > 0
    )

    with open(

        log_path,

        'a',

        encoding='utf-8' if already else 'utf-8-sig',

        newline=''

    ) as f:

        writer = csv.DictWriter(

            f,

            fieldnames=FIELDS,

            extrasaction='ignore'
        )

        if not already:

            writer.writeheader()

        writer.writerow(record)

        f.flush()


# ============================================================
# 09. Find exported Revit image
# ============================================================

def find_image(prefix):

    candidates = []

    for p in glob.glob(prefix + '*.png'):

        if os.path.isfile(p):

            candidates.append(p)

    if candidates:

        return max(

            candidates,

            key=lambda x: os.path.getmtime(x)
        )

    return None


# ============================================================
# 10. Add dimensions to PNG
# ============================================================

def annotate_png(img_path, row, record):

    from System.Drawing import Bitmap, Imaging

    from System.Drawing.Drawing2D import (
        SmoothingMode
    )

    def pretty(v):

        try:

            return (

                '{:.1f}'.format(float(v))

            ).rstrip('0').rstrip('.')

        except Exception:

            return str(v)

    length = record.get(

        'Length (m)',

        row.get('Length (m)', '')
    )

    width = record.get(

        'Width (m)',

        row.get('Width (m)', '')
    )

    floors = record.get(

        'Number of Stories',

        row.get('Number of Stories', '')
    )

    height = record.get(

        'Actual Total Height (m)',

        record.get('Expected Total Height (m)', '')
    )

    lines = [

        u'Task: {} / Run: {}'.format(

            row.get('Task ID', ''),

            row.get('Repeat', '')
        ),

        u'Length: {} m'.format(
            pretty(length)
        ),

        u'Width: {} m'.format(
            pretty(width)
        ),

        u'Height: {} m'.format(
            pretty(height)
        ),

        u'Floors: {}'.format(
            pretty(floors)
        )
    ]

    tmp_path = img_path + '.annotating.png'

    if os.path.isfile(tmp_path):

        raise RuntimeError(

            'A leftover temporary annotation file was found: '

            + tmp_path
        )

    original = Image.FromFile(img_path)

    bitmap = None
    graphics = None
    font = None
    bg = None
    fg = None

    try:

        bitmap = Bitmap(original)

    finally:

        original.Dispose()

    try:

        graphics = Graphics.FromImage(bitmap)

        graphics.SmoothingMode = (
            SmoothingMode.AntiAlias
        )

        font = Font('Arial', 19)

        bg = SolidBrush(

            Color.FromArgb(
                228, 255, 255, 255
            )
        )

        fg = SolidBrush(

            Color.FromArgb(
                255, 30, 35, 42
            )
        )

        box_w = min(

            430,

            max(
                280,
                bitmap.Width - 36
            )
        )

        graphics.FillRectangle(

            bg,

            RectangleF(

                18.0,

                18.0,

                float(box_w),

                170.0
            )
        )

        y = 29.0

        for line in lines:

            graphics.DrawString(

                line,

                font,

                fg,

                31.0,

                y
            )

            y += 30.0

        graphics.Flush()

        graphics.Dispose()

        graphics = None

        bitmap.Save(

            tmp_path,

            Imaging.ImageFormat.Png
        )

    finally:

        if graphics is not None:
            graphics.Dispose()

        if font is not None:
            font.Dispose()

        if bg is not None:
            bg.Dispose()

        if fg is not None:
            fg.Dispose()

        if bitmap is not None:
            bitmap.Dispose()

    if (

        not os.path.isfile(tmp_path)

        or os.path.getsize(tmp_path) < 2000
    ):

        raise RuntimeError(

            'The PNG with dimension annotations was not generated correctly: '

            + tmp_path
        )

    os.replace(

        tmp_path,

        img_path
    )


# ============================================================
# 11. Export Revit PNG
# ============================================================

def export_png(view, row, record):

    tid = str(

        row.get('Task ID', 'TASK')

    ).strip()

    rep = str(

        row.get('Repeat', '1')

    ).strip()

    filename = '{}_R{}_success.png'.format(

        tid,

        rep
    )

    final_path = os.path.join(

        shot_dir,

        filename
    )

    if os.path.exists(final_path):

        raise RuntimeError(

            'The screenshot already exists; overwriting is not permitted: '

            + final_path
        )

    prefix = os.path.join(

        shot_dir,

        '__revit_export_{}_R{}_'.format(

            tid,

            rep
        )
    )

    for previous in glob.glob(prefix + '*.png'):

        raise RuntimeError(

            'A leftover temporary image from the previous run was found; resolve it first: '

            + previous
        )

    opts = ImageExportOptions()

    opts.ExportRange = (
        ExportRange.SetOfViews
    )

    ids = List[ElementId]()

    ids.Add(view.Id)

    opts.SetViewsAndSheets(ids)

    opts.FilePath = prefix

    opts.ZoomType = (
        ZoomFitType.FitToPage
    )

    opts.FitDirection = (
        FitDirectionType.Horizontal
    )

    opts.PixelSize = 1600

    opts.ImageResolution = (
        ImageResolution.DPI_150
    )

    opts.HLRandWFViewsFileType = (
        ImageFileType.PNG
    )

    opts.ShadowViewsFileType = (
        ImageFileType.PNG
    )

    doc.ExportImage(opts)

    produced = find_image(prefix)

    if produced is None:

        raise RuntimeError(

            'No PNG was found after Revit ExportImage: '

            + prefix
        )

    os.rename(

        produced,

        final_path
    )

    if os.path.getsize(final_path) < 2000:

        raise RuntimeError(

            'The image file is abnormally small: '

            + final_path
        )

    try:

        annotate_png(

            final_path,

            row,

            record
        )

    except Exception as ann_ex:

        raise RuntimeError(

            'Image export succeeded, but dimension text annotation failed: '

            + str(ann_ex)
        )

    return final_path


# ============================================================
# 12. Create 3D capture view
# ============================================================

def create_view(
    floors,
    h,
    length,
    width,
    row
):

    types = list(

        FilteredElementCollector(doc)

        .OfClass(ViewFamilyType)

        .ToElements()
    )

    vtype = next(

        (

            x for x in types

            if x.ViewFamily
            == ViewFamily.ThreeDimensional
        ),

        None
    )

    if vtype is None:

        raise RuntimeError(
            'The Revit project lacks a 3D view type'
        )

    view = View3D.CreateIsometric(

        doc,

        vtype.Id
    )

    view.Name = 'TMP_CAPTURE_{}_R{}'.format(

        row.get('Task ID', 'T'),

        row.get('Repeat', '1')
    )

    view.DisplayStyle = (
        DisplayStyle.Shading
    )

    view.IsSectionBoxActive = True

    z = floors * h

    margin = max(

        2.0,

        0.06 * max(
            length,
            width,
            z
        )
    )

    bbox = BoundingBoxXYZ()

    bbox.Min = XYZ(

        -margin * FT,

        -margin * FT,

        -margin * FT
    )

    bbox.Max = XYZ(

        (length + margin) * FT,

        (width + margin) * FT,

        (z + margin) * FT
    )

    view.SetSectionBox(bbox)

    target = XYZ(

        length * FT / 2.0,

        width * FT / 2.0,

        z * FT / 2.0
    )

    distance = (

        max(length, width, z)

        * FT

        * 2.5
    )

    eye = target.Add(

        XYZ(

            distance,

            -distance,

            distance * 0.8
        )
    )

    forward = (

        target.Subtract(eye).Normalize()
    )

    up_raw = XYZ.BasisZ.Subtract(

        forward.Multiply(

            XYZ.BasisZ.DotProduct(
                forward
            )
        )
    )

    if up_raw.GetLength() < 1e-8:

        raise RuntimeError(

            'Unable to establish a valid up direction for the 3D view'
        )

    up = up_raw.Normalize()

    view.SetOrientation(

        ViewOrientation3D(

            eye,

            up,

            forward
        )
    )

    return view


# ============================================================
# 13. Generate BIM model for one experiment
# ============================================================

def run_one(row, index):

    record = base_record(

        row,

        index
    )

    ts = time.perf_counter()

    group = TransactionGroup(

        doc,

        'TEMP_EVAL_ROW_{}'.format(
            index
        )
    )

    tx = None

    group_started = False

    tx_started = False

    stage = 'Input Validation'

    try:

        if (

            row.get('API Status', '') != 'Success'

            or row.get('Parsing Status', '')
            != 'Format Passed'
        ):

            raise ValueError(

                'The initial API call or format parsing failed; '

                'Revit modeling was skipped'
            )

        length = float(row['Length (m)'])

        width = float(row['Width (m)'])

        h = float(row['Story Height (m)'])

        floors = int(row['Number of Stories'])

        if not all(

            math.isfinite(v)

            for v in [
                length,
                width,
                h
            ]
        ):

            raise ValueError(
                'The parameters contain non-finite numerical values'
            )

        if (

            min(length, width, h) <= 0

            or floors < 1
        ):

            raise ValueError(

                'Dimensions and story height must be greater than zero, '

                'and the number of stories must be a positive integer'
            )

        if (

            floors > 120

            or max(length, width, h) > 1000
        ):

            raise ValueError(

                'Parameters exceed the experimental script’s safe operating limits'
            )

        record.update({

            'Length (m)': length,

            'Width (m)': width,

            'Number of Stories': floors,

            'Story Height (m)': h,

            'Expected Total Height (m)': floors * h,

            'Expected Number of Levels': floors + 1,

            'Expected Number of Walls': 4 * floors,

            'Expected Number of Floors': floors
        })


        # ----------------------------------------------------
        # Check project types and families
        # ----------------------------------------------------

        stage = 'Check Project Families'

        walltypes = list(

            FilteredElementCollector(doc)

            .OfClass(WallType)

            .ToElements()
        )

        floortypes = list(

            FilteredElementCollector(doc)

            .OfClass(FloorType)

            .ToElements()
        )

        windowtypes = list(

            FilteredElementCollector(doc)

            .OfClass(FamilySymbol)

            .OfCategory(
                BuiltInCategory.OST_Windows
            )

            .ToElements()
        )

        if (

            not walltypes

            or not floortypes

            or not windowtypes
        ):

            raise RuntimeError(

                'The project lacks a wall type, '

                'floor type, or window family'
            )

        walltype = next(

            (

                w for w in walltypes

                if w.Kind == WallKind.Basic
            ),

            None
        )

        if walltype is None:

            raise RuntimeError(

                'The project lacks a Basic Wall type'
            )

        floortype = floortypes[0]

        windowtype = windowtypes[0]


        # ----------------------------------------------------
        # Start transaction group
        # ----------------------------------------------------

        stage = 'Start Transaction Group'

        if group.Start() != TransactionStatus.Started:

            raise RuntimeError(
                'Failed to start the transaction group'
            )

        group_started = True

        tx = Transaction(

            doc,

            'CREATE_TEMP_BIM'
        )

        if tx.Start() != TransactionStatus.Started:

            raise RuntimeError(
                'Failed to start the modeling transaction'
            )

        tx_started = True


        # ----------------------------------------------------
        # Create levels
        # ----------------------------------------------------

        stage = 'Create Levels'

        levels = []

        for n in range(floors + 1):

            lv = Level.Create(

                doc,

                n * h * FT
            )

            lv.Name = (

                'TMP_ROW{}_LEVEL{}'.format(

                    index,

                    n
                )
            )

            levels.append(lv)

        record['Actual Number of Levels'] = len(levels)

        record['Actual Total Height (m)'] = (

            levels[-1].Elevation

            - levels[0].Elevation

        ) * 0.3048


        # ----------------------------------------------------
        # Create walls
        # ----------------------------------------------------

        stage = 'Create Walls'

        L = length * FT

        W = width * FT

        pts = [

            XYZ(0, 0, 0),

            XYZ(L, 0, 0),

            XYZ(L, W, 0),

            XYZ(0, W, 0)
        ]

        walls_by_floor = []

        walls = []

        for fi in range(floors):

            walls_on_level = []

            for side in range(4):

                line = Line.CreateBound(

                    pts[side],

                    pts[(side + 1) % 4]
                )

                wall = Wall.Create(

                    doc,

                    line,

                    walltype.Id,

                    levels[fi].Id,

                    h * FT,

                    0.0,

                    False,

                    False
                )

                walls.append(wall)

                walls_on_level.append(wall)

            walls_by_floor.append(
                walls_on_level
            )

        record['Actual Number of Walls'] = len(walls)


        # ----------------------------------------------------
        # Create windows
        # ----------------------------------------------------

        stage = 'Create Windows'

        if not windowtype.IsActive:

            windowtype.Activate()

        doc.Regenerate()

        win_count = 0

        for fi in range(floors):

            for wall in walls_by_floor[fi]:

                curve = wall.Location.Curve

                usable = (

                    curve.Length

                    - 2 * FT
                )

                if usable <= 0:

                    continue

                count = max(

                    1,

                    int(
                        usable / (3.6 * FT)
                    )
                )

                p = curve.GetEndPoint(0)

                q = curve.GetEndPoint(1)

                for ki in range(count):

                    ratio = (

                        (ki + 0.5) / count
                    )

                    ip = XYZ(

                        p.X
                        + (q.X - p.X) * ratio,

                        p.Y
                        + (q.Y - p.Y) * ratio,

                        levels[fi].Elevation
                    )

                    inst = doc.Create.NewFamilyInstance(

                        ip,

                        windowtype,

                        wall,

                        levels[fi],

                        StructuralType.NonStructural
                    )

                    sill = inst.get_Parameter(

                        BuiltInParameter
                        .INSTANCE_SILL_HEIGHT_PARAM
                    )

                    if (

                        sill is not None

                        and not sill.IsReadOnly
                    ):

                        sill.Set(
                            0.9 * FT
                        )

                    win_count += 1

        record['Number of Windows'] = win_count


        # ----------------------------------------------------
        # Create slabs and roof slab
        # ----------------------------------------------------

        stage = 'Create Floors and Roof Panels'

        loop = CurveLoop()

        for j in range(4):

            loop.Append(

                Line.CreateBound(

                    pts[j],

                    pts[(j + 1) % 4]
                )
            )

        loops = List[CurveLoop]()

        loops.Add(loop)

        slabs = []

        for fi in range(floors):

            slab = Floor.Create(

                doc,

                loops,

                floortype.Id,

                levels[fi].Id
            )

            slabs.append(slab)

        record['Actual Number of Floors'] = len(slabs)

        roof = Floor.Create(

            doc,

            loops,

            floortype.Id,

            levels[-1].Id
        )

        record['Number of Roof Panels'] = (

            1 if roof is not None else 0
        )


        # ----------------------------------------------------
        # Geometry verification
        # Original 0.01m tolerance retained.
        # ----------------------------------------------------

        stage = 'Actual Geometry Verification'

        doc.Regenerate()

        edges = [

            w.Location.Curve.Length * 0.3048

            for w in walls_by_floor[0]
        ]

        dims_ok = (

            len(edges) == 4

            and abs(edges[0] - length) < 0.01

            and abs(edges[1] - width) < 0.01

            and abs(edges[2] - length) < 0.01

            and abs(edges[3] - width) < 0.01
        )

        ok = (

            dims_ok

            and len(levels) == floors + 1

            and len(walls) == 4 * floors

            and len(slabs) == floors

            and roof is not None

            and abs(

                record['Actual Total Height (m)']

                - h * floors

            ) < 0.01
        )

        record['Model Verification'] = (

            'Passed'

            if ok

            else 'Failed'
        )

        record['Modeling Status'] = (

            'Success'

            if ok

            else 'Verification Failed'
        )


        # ----------------------------------------------------
        # Create screenshot view
        # ----------------------------------------------------

        if ok:

            stage = 'Create Screenshot View'

            view = create_view(

                floors,

                h,

                length,

                width,

                row
            )

        else:

            view = None


        # ----------------------------------------------------
        # Commit temporary BIM transaction
        # ----------------------------------------------------

        stage = 'Commit Temporary Modeling Transaction'

        commit_status = tx.Commit()

        tx_started = (

            commit_status == TransactionStatus.Started
        )

        if commit_status != TransactionStatus.Committed:

            raise RuntimeError(

                'The modeling transaction was not committed successfully: '

                + str(commit_status)
            )


        # ----------------------------------------------------
        # Export screenshot
        # ----------------------------------------------------

        if ok:

            stage = 'Export PNG'

            try:

                record['Screenshot File'] = export_png(

                    view,

                    row,

                    record
                )

                record['Screenshot Status'] = 'Success'

            except Exception as image_error:

                record['Screenshot Status'] = 'Failure'

                record['Screenshot Error'] = (

                    '{}: {}'.format(

                        type(image_error).__name__,

                        str(image_error)
                    )

                )[:1200]

        else:

            record['Screenshot Status'] = (

                'Not Executed (Model Verification Failed)'
            )


    except Exception as e:

        record['Modeling Status'] = 'Failure'

        record['Model Verification'] = 'Failed'

        record['Failure Stage'] = stage

        record['Error Message'] = (

            '{}: {}'.format(

                type(e).__name__,

                str(e)
            )

        )[:1500]

        if record['Screenshot Status'] == 'Not Executed':

            record['Screenshot Status'] = (

                'Not Executed (Modeling Failed)'
            )


    finally:

        # Roll back unfinished transaction.

        if tx_started and tx is not None:

            try:

                if tx.GetStatus() == TransactionStatus.Started:

                    tx.RollBack()

            except Exception as ex:

                record['Error Message'] += (

                    ' | tx rollback: '

                    + str(ex)
                )


        # Roll back temporary BIM elements and views.

        if group_started:

            try:

                rollback_status = group.RollBack()

                if rollback_status != TransactionStatus.RolledBack:

                    raise RuntimeError(

                        'The transaction group did not roll back normally: '

                        + str(rollback_status)
                    )

                record['Rollback Status'] = 'Success'

            except Exception as ex:

                record['Rollback Status'] = 'Failure'

                record['Error Message'] += (

                    ' | group rollback: '

                    + str(ex)
                )

                record['Modeling Status'] = (

                    'Rollback Failed (Stop Subsequent Batches)'
                )

        record['Total Elapsed Time (s)'] = round(

            time.perf_counter() - ts,

            3
        )

    return record


# ============================================================
# 14. Main integrated batch workflow
# ============================================================

# Close Dynamo-managed transactions before starting
# native Revit transactions.

try:

    TransactionManager.Instance.ForceCloseTransaction()

except Exception:

    pass


# ------------------------------------------------------------
# Validate inputs
# ------------------------------------------------------------

if not csv_path or not os.path.isfile(csv_path):

    OUT = (

        'IN[0] task CSV path is invalid: '

        + csv_path
    )

elif not KEY:

    OUT = (

        'OpenAI API key not found: '

        'set OPENAI_API_KEY, '

        'or provide the API key through IN[5].'
    )

elif start < 0 or batch < 1:

    OUT = (

        'IN[1] must be >= 0 and IN[2] must be >= 1'
    )

elif (

    os.path.normcase(os.path.abspath(log_path))

    == os.path.normcase(os.path.abspath(csv_path))
):

    OUT = (

        'The log path must not overwrite the input CSV'
    )

else:


    # --------------------------------------------------------
    # Create output directories
    # --------------------------------------------------------

    if not os.path.isdir(shot_dir):

        os.makedirs(shot_dir)

    log_folder = os.path.dirname(log_path)

    if log_folder and not os.path.isdir(log_folder):

        os.makedirs(log_folder)


    # --------------------------------------------------------
    # Read original task CSV
    # --------------------------------------------------------

    with open(

        csv_path,

        'r',

        encoding='utf-8-sig',

        newline=''

    ) as f:

        task_reader = csv.DictReader(f)

        input_fields = task_reader.fieldnames or []

        rows = list(task_reader)

    required = [

        'Task ID',

        'Repeat',

        'Natural Language Architectural Design Task'
    ]

    missing = [

        k for k in required

        if k not in input_fields
    ]

    if missing:

        OUT = (

            'The task CSV is missing fields: '

            + ', '.join(missing)
        )

    elif not rows:

        OUT = 'The input task CSV is empty'

    else:


        # ----------------------------------------------------
        # Resume interrupted experiment
        # ----------------------------------------------------

        done = set()

        if (

            os.path.isfile(log_path)

            and os.path.getsize(log_path) > 0
        ):

            with open(

                log_path,

                'r',

                encoding='utf-8-sig',

                newline=''

            ) as f:

                old_reader = csv.DictReader(f)

                if old_reader.fieldnames != FIELDS:

                    raise RuntimeError(

                        'The existing log format does not match the GPT script; '

                        'use a new log filename.'
                    )

                for old in old_reader:

                    # Prevent mixing different configurations.

                    if (

                        old.get('Model Name', '')
                        != MODEL

                        or old.get('Prompt Fingerprint', '')
                        != PROMPT_HASH

                        or old.get('Temperature', '')
                        != str(TEMPERATURE)

                        or old.get('Top_p', '')
                        != str(TOP_P)

                        or old.get('API Provider', '')
                        != PROVIDER

                        or old.get('API Endpoint', '')
                        != API_ENDPOINT

                        or old.get('Reasoning_effort', '')
                        != REASONING_EFFORT

                        or old.get('Thinking Mode', '')
                        != (
                            'Enabled'
                            if ENABLE_THINKING
                            else 'Disabled'
                        )
                    ):

                        raise RuntimeError(

                            'The existing log contains a different experimental configuration; '

                            'use a new log file and screenshot directory.'
                        )

                    try:

                        old_index = int(
                            old['Input Row Number']
                        )

                    except Exception:

                        raise RuntimeError(

                            'The existing log contains an invalid input row number'
                        )

                    # Verify that resumed rows correspond
                    # to the same original task file.

                    if not 0 <= old_index < len(rows):

                        raise RuntimeError(

                            'An input row number in the existing log is outside the task CSV range'
                        )

                    for field in required:

                        if old.get(field, '') != rows[old_index].get(field, ''):

                            raise RuntimeError(

                                'The existing log does not match the current task CSV: '

                                + str(old_index)
                            )

                    if old_index in done:

                        raise RuntimeError(

                            'The existing log contains a duplicate input row number: '

                            + str(old_index)
                        )

                    if old.get('Rollback Status', '') == 'Failure':

                        raise RuntimeError(

                            'The existing log recorded a rollback failure. '

                            'Check the Revit project and then use a new experiment directory.'
                        )

                    done.add(old_index)


        # ----------------------------------------------------
        # Run experiments
        # ----------------------------------------------------

        results = []

        for idx in range(

            start,

            min(

                len(rows),

                start + batch
            )
        ):

            # Skip rows already recorded.

            if idx in done:

                continue

            source = rows[idx]

            # Read only original task information.
            # Never reuse previous model outputs.

            row = {

                'Task ID': source.get(
                    'Task ID',
                    ''
                ),

                'Repeat': source.get(
                    'Repeat',
                    ''
                ),

                'Category': source.get(
                    'Category',
                    ''
                ),

                'Complexity': source.get(
                    'Complexity',
                    ''
                ),

                'Natural Language Architectural Design Task': source.get(
                    'Natural Language Architectural Design Task',
                    ''
                )
            }

            row['Timestamp'] = (

                datetime.datetime.now()

                .astimezone()

                .isoformat(
                    timespec='seconds'
                )
            )


            # ------------------------------------------------
            # GPT request
            # ------------------------------------------------

            answer, latency, error, metadata = call_llm(

                row['Natural Language Architectural Design Task']
            )

            row.update(metadata)

            row['Response Time (s)'] = latency

            row['Raw LLM Output'] = answer

            row['API Status'] = (

                'Success'

                if not error

                else 'Failure'
            )

            row['API Error'] = error


            # ------------------------------------------------
            # Strict parameter parsing
            # ------------------------------------------------

            if not error:

                try:

                    row.update(

                        parse_response(answer)
                    )

                except Exception as parse_error:

                    row['Parsing Status'] = 'Parsing Exception'

                    row['Parsing Error'] = str(
                        parse_error
                    )

            else:

                row['Parsing Status'] = (

                    'Not Executed (API Failed)'
                )


            # ------------------------------------------------
            # Revit modeling
            # ------------------------------------------------

            if row['Parsing Status'] == 'Format Passed':

                result = run_one(

                    row,

                    idx
                )

            else:

                result = base_record(

                    row,

                    idx
                )

                result.update({

                    'Modeling Status': 'Not Executed',

                    'Model Verification': 'Not Executed',

                    'Screenshot Status': 'Not Executed',

                    'Failure Stage': (

                        'API Call'

                        if error

                        else 'Output Parsing'
                    ),

                    'Error Message': (

                        error

                        or row.get('Parsing Error', '')

                        or (

                            'GPT returned empty content'

                            if not answer.strip()

                            else 'Did not match the predefined English five-field format'
                        )
                    )
                })


            # ------------------------------------------------
            # Calculate runtime
            # ------------------------------------------------

            bim_elapsed = float(

                result.get(

                    'Total Elapsed Time (s)',

                    0

                ) or 0
            )

            result['Modeling Time (s)'] = round(

                bim_elapsed,

                3
            )

            result['Total Elapsed Time (s)'] = round(

                float(latency)

                + bim_elapsed,

                3
            )


            # ------------------------------------------------
            # Save experiment result
            # ------------------------------------------------

            save_record(result)

            results.append(result)

            # Stop immediately when cleanup fails.

            if result['Rollback Status'] == 'Failure':

                break

            # Stop on persistent configuration or
            # permission errors to avoid hundreds of
            # identical failed requests.

            if error.startswith((

                'HTTP 400:',

                'HTTP 401:',

                'HTTP 403:',

                'HTTP 404:',

                'HTTP 429:'

            )):

                break


        # ----------------------------------------------------
        # Dynamo output
        # ----------------------------------------------------

        OUT = {

            'Current Model': MODEL,

            'API Provider': PROVIDER,

            'Temperature': TEMPERATURE,

            'Top_p': TOP_P,

            'Thinking Mode': (

                'Enabled'

                if ENABLE_THINKING

                else 'Disabled'
            ),

            'Reasoning_effort': REASONING_EFFORT,

            'New Rows in This Run': len(results),

            'Total Task Rows': len(rows),

            'Current Total Log Rows': (

                len(done)

                + len(results)
            ),

            'Prompt Fingerprint': PROMPT_HASH,

            'Log Path': log_path,

            'Screenshot Directory': shot_dir,

            'Results Overview': [

                {

                    'Task': r['Task ID'],

                    'Repeat': r['Repeat'],

                    'Model': r['Model Name'],

                    'Returned Model': r.get(

                        'Returned Model Name',

                        ''
                    ),

                    'API': r['API Status'],

                    'API Error': r['API Error'],

                    'Parsing': r['Parsing Status'],

                    'Modeling': r['Modeling Status'],

                    'Screenshot': r['Screenshot Status'],

                    'Input Tokens': r.get(

                        'Input Tokens',

                        ''
                    ),

                    'Output Tokens': r.get(

                        'Output Tokens',

                        ''
                    ),

                    'Total Tokens': r.get(

                        'Total Tokens',

                        ''
                    ),

                    'Reasoning Tokens': r.get(

                        'Reasoning Tokens',

                        ''
                    ),

                    'Response Time (s)': r.get(

                        'Response Time (s)',

                        ''
                    ),

                    'Finish Reason': r.get(

                        'Finish Reason',

                        ''
                    ),

                    'Failure Stage': r.get(

                        'Failure Stage',

                        ''
                    ),

                    'Error Message': r.get(

                        'Error Message',

                        ''
                    )
                }

                for r in results
            ]
        }
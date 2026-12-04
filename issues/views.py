import json

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from issues.models import CriticalIssue, Issue, LowPriorityIssue, Reporter


# ---------------------------------------------------------------------------
# JSON file helpers
# ---------------------------------------------------------------------------

def read_json(path):
    """Return the list stored in `path`, or [] if the file is missing/empty."""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            return json.loads(content) if content else []
    except FileNotFoundError:
        return []


def write_json(path, records):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(records, f, indent=2, ensure_ascii=False)


def parse_body(request):
    """Parse the request body as a JSON object. Raises ValueError otherwise."""
    try:
        data = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        raise ValueError('Request body must be valid JSON')
    if not isinstance(data, dict):
        raise ValueError('Request body must be a JSON object')
    return data


def require_fields(data, fields):
    for field in fields:
        if field not in data:
            raise ValueError(f"Missing required field: '{field}'")


def next_id(records):
    return max((r['id'] for r in records), default=0) + 1


def find_by_id(records, record_id):
    for record in records:
        if record['id'] == record_id:
            return record
    return None


def parse_id_param(raw):
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ValueError('id must be an integer')


# ---------------------------------------------------------------------------
# /api/reporters/
# ---------------------------------------------------------------------------

@csrf_exempt
def reporters(request):
    if request.method == 'GET':
        return get_reporters(request)
    if request.method == 'POST':
        return create_reporter(request)
    return JsonResponse({'error': f'Method {request.method} not allowed'}, status=405)


def get_reporters(request):
    records = read_json(settings.REPORTERS_FILE)
    raw_id = request.GET.get('id')

    if raw_id is None:
        return JsonResponse(records, safe=False, status=200)

    try:
        reporter_id = parse_id_param(raw_id)
    except ValueError as e:
        return JsonResponse({'error': str(e)}, status=400)

    reporter = find_by_id(records, reporter_id)
    if reporter is None:
        return JsonResponse({'error': 'Reporter not found'}, status=404)
    return JsonResponse(reporter, status=200)


def create_reporter(request):
    records = read_json(settings.REPORTERS_FILE)
    try:
        data = parse_body(request)
        require_fields(data, ['name', 'email', 'team'])
        reporter = Reporter(
            id=data.get('id', next_id(records)),
            name=data['name'],
            email=data['email'],
            team=data['team'],
        )
        reporter.validate()
    except ValueError as e:
        return JsonResponse({'error': str(e)}, status=400)

    if find_by_id(records, reporter.id) is not None:
        return JsonResponse(
            {'error': f'Reporter with id {reporter.id} already exists'}, status=409
        )

    records.append(reporter.to_dict())
    write_json(settings.REPORTERS_FILE, records)
    return JsonResponse(reporter.to_dict(), status=201)


# ---------------------------------------------------------------------------
# /api/issues/
# ---------------------------------------------------------------------------

@csrf_exempt
def issues(request):
    if request.method == 'GET':
        return get_issues(request)
    if request.method == 'POST':
        return create_issue(request)
    return JsonResponse({'error': f'Method {request.method} not allowed'}, status=405)


def get_issues(request):
    records = read_json(settings.ISSUES_FILE)
    raw_id = request.GET.get('id')
    status = request.GET.get('status')

    if raw_id is not None:
        try:
            issue_id = parse_id_param(raw_id)
        except ValueError as e:
            return JsonResponse({'error': str(e)}, status=400)
        issue = find_by_id(records, issue_id)
        if issue is None:
            return JsonResponse({'error': 'Issue not found'}, status=404)
        return JsonResponse(issue, status=200)

    if status is not None:
        if status not in Issue.ALLOWED_STATUSES:
            return JsonResponse(
                {'error': f"Invalid status '{status}'. "
                          f"Allowed: {', '.join(Issue.ALLOWED_STATUSES)}"},
                status=400,
            )
        records = [r for r in records if r['status'] == status]

    return JsonResponse(records, safe=False, status=200)


def build_issue(data, issue_id):
    """Pick the right Issue subclass based on priority (Part B)."""
    kwargs = dict(
        id=issue_id,
        title=data['title'],
        description=data.get('description', ''),
        status=data.get('status', 'open'),
        priority=data['priority'],
        reporter_id=data['reporter_id'],
    )
    if data['priority'] == 'critical':
        return CriticalIssue(**kwargs)
    elif data['priority'] == 'low':
        return LowPriorityIssue(**kwargs)
    else:
        return Issue(**kwargs)


def create_issue(request):
    records = read_json(settings.ISSUES_FILE)
    try:
        data = parse_body(request)
        require_fields(data, ['title', 'priority', 'reporter_id'])
        issue = build_issue(data, data.get('id', next_id(records)))
        issue.validate()
    except ValueError as e:
        return JsonResponse({'error': str(e)}, status=400)

    if find_by_id(records, issue.id) is not None:
        return JsonResponse(
            {'error': f'Issue with id {issue.id} already exists'}, status=409
        )

    reporters_list = read_json(settings.REPORTERS_FILE)
    if find_by_id(reporters_list, issue.reporter_id) is None:
        return JsonResponse(
            {'error': f'Reporter with id {issue.reporter_id} does not exist'},
            status=400,
        )

    records.append(issue.to_dict())
    write_json(settings.ISSUES_FILE, records)

    response_data = issue.to_dict()
    response_data['message'] = issue.describe()
    return JsonResponse(response_data, status=201)

class Create:
    method = 'POST'
    slug = False


class Update:
    method = 'PUT'
    slug = True


class BulkUpdate:
    method = 'PUT'
    slug = False


class Patch:
    method = 'PATCH'
    slug = True


class Fetch:
    method = 'GET'
    slug = True


class List:
    method = 'GET'
    slug = False


class Delete:
    method = 'DELETE'
    slug = True

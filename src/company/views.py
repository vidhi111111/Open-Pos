from flask import jsonify, make_response, request
from flask_security import auth_token_required, roles_accepted

from src import BaseView, api, bp
from src.utils.methods import Create, Fetch, List, Update
from src.utils.security import active_tenant_required
from .resources import CompanyResource
from .task import get_company_stats


@api.register(url='/companies')
class CompanyView(BaseView):
    api_methods = [List, Fetch, Create, Update]

    @classmethod
    def get_resource(cls):
        return CompanyResource


@bp.route('/companies/stats', methods=['GET'])
@auth_token_required
@active_tenant_required
@roles_accepted('super_admin')
def company_stats():
    data = get_company_stats(request.args.get('year'))
    return make_response(jsonify({'success': True, 'data': data}), 200)

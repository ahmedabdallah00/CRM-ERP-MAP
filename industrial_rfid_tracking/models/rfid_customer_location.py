# -*- coding: utf-8 -*-
from odoo import api, fields, models, _

FACTORY_LAT = 30.990318682749763
FACTORY_LNG = 31.162319671162937


class RfidCustomerLocation(models.Model):
    """Retail customer site — mall, shop, or delivery point (CRM-linked)."""
    _name = 'rfid.customer.location'
    _description = 'RFID Customer Location'
    _order = 'name'
    _rec_name = 'name'

    name = fields.Char(required=True, index=True)
    code = fields.Char(
        string='Location Code',
        required=True,
        index=True,
        help='Sent by edge devices or logistics (e.g. MALL-01).',
    )
    location_type = fields.Selection(
        selection=[
            ('mall', 'Shopping Mall'),
            ('shop', 'Retail Shop'),
            ('customer', 'Customer Site'),
        ],
        string='Type',
        required=True,
        default='customer',
        index=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='CRM Customer',
        required=True,
        ondelete='restrict',
        index=True,
        help='Linked Odoo contact / customer record.',
    )
    latitude = fields.Float(string='Latitude', digits=(10, 7), required=True)
    longitude = fields.Float(string='Longitude', digits=(10, 7), required=True)
    address = fields.Char(string='Address')
    phone = fields.Char(related='partner_id.phone', readonly=False)
    email = fields.Char(related='partner_id.email', readonly=False)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
    )
    distance_from_factory_m = fields.Float(
        string='Road Distance from Factory (m)',
        digits=(12, 1),
    )
    distance_straight_m = fields.Float(
        string='Straight Distance from Factory (m)',
        digits=(12, 1),
    )
    distance_from_factory_km = fields.Float(
        string='Road Distance from Factory (km)',
        compute='_compute_distance_km',
        digits=(8, 2),
    )
    partner_city = fields.Char(related='partner_id.city', string='City')
    partner_country = fields.Many2one(related='partner_id.country_id', string='Country')
    delivery_edge_count = fields.Integer(compute='_compute_delivery_edge_count')
    crm_lead_count = fields.Integer(compute='_compute_crm_lead_count')

    _sql_constraints = [
        ('code_company_uniq', 'unique(code, company_id)', 'Location code must be unique per company.'),
    ]

    @api.depends('distance_from_factory_m')
    def _compute_distance_km(self):
        for loc in self:
            loc.distance_from_factory_km = (loc.distance_from_factory_m or 0.0) / 1000.0

    def _refresh_road_distance_from_factory(self):
        from odoo.addons.industrial_rfid_tracking.services.geo_utils import haversine_m
        from odoo.addons.industrial_rfid_tracking.services.route_utils import road_distance_m
        for loc in self:
            straight = haversine_m(FACTORY_LAT, FACTORY_LNG, loc.latitude, loc.longitude)
            road = road_distance_m(FACTORY_LAT, FACTORY_LNG, loc.latitude, loc.longitude)
            loc.write({
                'distance_from_factory_m': road if road else straight,
                'distance_straight_m': straight,
            })

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._refresh_road_distance_from_factory()
        return records

    def write(self, vals):
        res = super().write(vals)
        if {'latitude', 'longitude'} & set(vals):
            self._refresh_road_distance_from_factory()
        return res

    def _compute_delivery_edge_count(self):
        Edge = self.env['rfid.movement.edge']
        for loc in self:
            loc.delivery_edge_count = Edge.search_count([
                ('to_customer_location_id', '=', loc.id),
            ])

    def _compute_crm_lead_count(self):
        Lead = self.env['crm.lead']
        for loc in self:
            loc.crm_lead_count = Lead.search_count([
                ('rfid_customer_location_id', '=', loc.id),
            ])

    @api.model
    def find_by_code(self, code, company=None):
        if not code:
            return self.env['rfid.customer.location']
        company = company or self.env.company
        loc = self.search([('code', '=', code), ('company_id', '=', company.id)], limit=1)
        return loc or self.search([('code', '=', code)], limit=1)

    @api.model
    def seed_customer_demo_data(self):
        """Create Mall 1 + Shop 1 CRM customers, locations, and warehouse delivery edges."""
        Partner = self.env['res.partner'].sudo()
        Reader = self.env['rfid.reader'].sudo()
        Edge = self.env['rfid.movement.edge'].sudo()
        Tag = self.env['rfid.tag'].sudo()

        specs = [
            {
                'code': 'MALL-01',
                'name': 'Mall 1',
                'location_type': 'mall',
                'lat': 30.978184348162394,
                'lng': 31.168496035447323,
                'partner_name': 'Mall 1 — Retail Customer',
                'street': 'Mall 1, Retail District',
                'phone': '+20 100 111 0001',
                'email': 'mall1@retail-customer.example',
            },
            {
                'code': 'SHOP-01',
                'name': 'Shop 1',
                'location_type': 'shop',
                'lat': 30.979606324008895,
                'lng': 31.17566676406758,
                'partner_name': 'Shop 1 — Retail Customer',
                'street': 'Shop 1, High Street',
                'phone': '+20 100 111 0002',
                'email': 'shop1@retail-customer.example',
            },
        ]

        warehouse = Reader.search([('reader_id', '=', 'WH-01')], limit=1)
        tag = Tag.search([('tag_uid', '=', 'BATCH-DEMO-001')], limit=1)
        if not tag:
            tag = Tag.create({
                'tag_uid': 'BATCH-DEMO-001',
                'status': 'in_transit',
            })

        for spec in specs:
            partner = Partner.search([('name', '=', spec['partner_name'])], limit=1)
            if not partner:
                partner = Partner.create({
                    'name': spec['partner_name'],
                    'street': spec['street'],
                    'phone': spec['phone'],
                    'email': spec['email'],
                    'company_type': 'company',
                    'is_company': True,
                })

            loc = self.search([('code', '=', spec['code'])], limit=1)
            vals = {
                'name': spec['name'],
                'code': spec['code'],
                'location_type': spec['location_type'],
                'partner_id': partner.id,
                'latitude': spec['lat'],
                'longitude': spec['lng'],
                'address': spec['street'],
            }
            if loc:
                loc.write(vals)
            else:
                loc = self.create(vals)

            if warehouse and not Edge.search([
                ('tag_uid', '=', tag.tag_uid),
                ('to_customer_location_id', '=', loc.id),
            ], limit=1):
                Edge.create_delivery_edge(
                    tag=tag,
                    from_reader=warehouse,
                    customer_location=loc,
                    event_type='delivery',
                )

        self.search([])._refresh_road_distance_from_factory()
        Edge.recalculate_road_distances()
        self._seed_crm_opportunities()

    def _seed_crm_opportunities(self):
        """Demo CRM opportunities for Mall 1 and Shop 1 deliveries."""
        Lead = self.env['crm.lead'].sudo()
        Edge = self.env['rfid.movement.edge'].sudo()
        for loc in self.search([]):
            edge = Edge.search([
                ('to_customer_location_id', '=', loc.id),
            ], order='id desc', limit=1)
            if not edge or not loc.partner_id:
                continue
            name = f'RFID Delivery — {loc.name} ({loc.code})'
            if Lead.search([('name', '=', name)], limit=1):
                continue
            Lead.create({
                'name': name,
                'partner_id': loc.partner_id.id,
                'type': 'opportunity',
                'user_id': self.env.ref('base.user_admin').id,
                'description': (
                    f'Demo CRM opportunity for {loc.name}.\n'
                    f'Road distance from factory: {loc.distance_from_factory_km:.2f} km\n'
                    f'Contact: {loc.partner_id.phone or "—"} / {loc.partner_id.email or "—"}'
                ),
                'rfid_customer_location_id': loc.id,
                'rfid_delivery_distance_km': loc.distance_from_factory_km,
                'rfid_movement_edge_id': edge.id,
                'rfid_tag_uid': edge.tag_uid,
            })

    @api.model
    def sync_crm_lead_owners(self):
        """Re-assign RFID CRM opportunities to admin so they appear in Pipeline."""
        admin = self.env.ref('base.user_admin', raise_if_not_found=False)
        if not admin:
            return
        self.env['crm.lead'].sudo().search([
            ('rfid_customer_location_id', '!=', False),
        ]).write({'user_id': admin.id})

    def action_view_crm_leads(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('CRM Opportunities'),
            'res_model': 'crm.lead',
            'view_mode': 'list,form',
            'domain': [('rfid_customer_location_id', '=', self.id)],
            'context': {
                'default_partner_id': self.partner_id.id,
                'default_rfid_customer_location_id': self.id,
            },
        }

    def action_view_deliveries(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Deliveries to %s') % self.name,
            'res_model': 'rfid.movement.edge',
            'view_mode': 'list',
            'domain': [('to_customer_location_id', '=', self.id)],
        }

# -*- coding: utf-8 -*-
"""Link RFID sewing-line events to Odoo Manufacturing Orders."""
import logging

from odoo import fields

_logger = logging.getLogger(__name__)

MFG_STATION_TYPES = frozenset({
    'knitting', 'cutting', 'sewing', 'finishing', 'packaging',
})
MFG_EVENT_TYPES = frozenset({
    'operator_login', 'machine_start', 'production', 'machine_stop',
})
DEMO_PRODUCT_CODE = 'RFID-GARMENT-01'


class RfidManufacturingService:

    def __init__(self, env):
        self.env = env

    def _enabled(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'industrial_rfid_tracking.mrp_enabled', 'True',
        ) == 'True'

    def handle_event(self, event, tag, reader):
        """Create/update MO from RFID events at manufacturing stations."""
        if not self._enabled() or not event or not tag:
            return self.env['mrp.production']

        if event.event_type not in MFG_EVENT_TYPES:
            return self.env['mrp.production']

        if reader and reader.station_type not in MFG_STATION_TYPES:
            return self.env['mrp.production']

        mo = tag.production_id
        if not mo or mo.state in ('done', 'cancel'):
            mo = self._find_open_mo(tag) or self._create_mo(event, tag, reader)

        if not mo:
            return mo

        if event.event_type in ('operator_login', 'machine_start'):
            self._ensure_mo_running(mo, event, tag, reader)
        elif event.event_type == 'production':
            self._apply_production(mo, event, tag, reader)
        elif event.event_type == 'machine_stop':
            self._maybe_close_mo(mo, event, tag)

        tag.sudo().write({
            'production_id': mo.id,
            'product_id': mo.product_id.id,
        })
        event.sudo().write({
            'production_id': mo.id,
            'processed': True,
        })
        return mo

    def _demo_product(self):
        Product = self.env['product.product'].sudo()
        product = Product.search([('default_code', '=', DEMO_PRODUCT_CODE)], limit=1)
        if product:
            return product
        return Product.create({
            'name': 'Textile Garment (RFID Demo)',
            'default_code': DEMO_PRODUCT_CODE,
            'type': 'consu',
            'is_storable': True,
        })

    def _find_open_mo(self, tag):
        return self.env['mrp.production'].sudo().search([
            ('origin', '=', f'RFID/{tag.tag_uid}'),
            ('state', 'in', ('draft', 'confirmed', 'progress', 'to_close')),
            ('company_id', '=', tag.company_id.id),
        ], order='id desc', limit=1)

    def _create_mo(self, event, tag, reader):
        Production = self.env['mrp.production'].sudo()
        product = tag.product_id or self._demo_product()
        qty = float(self.env['ir.config_parameter'].sudo().get_param(
            'industrial_rfid_tracking.mrp_default_qty', '10',
        ))
        mo = Production.create({
            'product_id': product.id,
            'product_qty': qty,
            'origin': f'RFID/{tag.tag_uid}',
            'company_id': tag.company_id.id,
        })
        mo.action_confirm()
        self._post_mo_message(
            mo,
            f'RFID MO created from tag <b>{tag.tag_uid}</b> at '
            f'{reader.station_name if reader else "station"}.',
        )
        return mo

    def _ensure_mo_running(self, mo, event, tag, reader):
        if mo.state == 'draft':
            mo.action_confirm()
        if mo.state == 'confirmed':
            try:
                mo.button_plan()
            except Exception:
                pass
            if hasattr(mo, 'action_start'):
                try:
                    mo.action_start()
                except Exception:
                    mo.write({'state': 'progress'})
        self._post_mo_message(
            mo,
            f'Operator <b>{event.operator or tag.tag_uid}</b> logged in at '
            f'{reader.station_name if reader else "station"}.',
        )

    def _apply_production(self, mo, event, tag, reader):
        if mo.state in ('draft', 'cancel', 'done'):
            return
        if mo.state == 'confirmed':
            self._ensure_mo_running(mo, event, tag, reader)

        target = float(mo.product_qty or 0)
        if event.production_count:
            new_qty = min(float(event.production_count), target)
        else:
            new_qty = min(float(mo.qty_producing or 0) + 1.0, target)

        mo.write({'qty_producing': new_qty})
        self._post_mo_message(
            mo,
            f'RFID production scan: qty <b>{new_qty:g}</b> / {target:g} '
            f'({reader.station_name if reader else "station"}).',
        )

        if new_qty >= target and target > 0:
            self._close_mo(mo, tag)

    def _maybe_close_mo(self, mo, event, tag):
        if mo.state in ('done', 'cancel'):
            return
        qty = float(mo.qty_producing or 0)
        target = float(mo.product_qty or 0)
        if qty >= target and target > 0:
            self._close_mo(mo, tag)
        else:
            self._post_mo_message(
                mo,
                f'Machine stop — MO paused at <b>{qty:g}</b> / {target:g}.',
            )

    def _close_mo(self, mo, tag):
        if mo.state == 'done':
            return
        try:
            mo.button_mark_done()
        except Exception as exc:
            _logger.warning('button_mark_done failed for MO %s: %s', mo.name, exc)
            try:
                mo.write({'qty_producing': mo.product_qty, 'state': 'done'})
            except Exception:
                pass
        tag.sudo().write({'status': 'completed'})
        self._post_mo_message(mo, f'RFID batch <b>{tag.tag_uid}</b> — manufacturing order completed.')

    def _post_mo_message(self, mo, body):
        try:
            mo.message_post(body=body, message_type='notification')
        except Exception:
            pass

    @classmethod
    def seed_demo_master_data(cls, env):
        """Product + link sewing reader to production location (safe to re-run)."""
        service = cls(env)
        product = service._demo_product()

        reader = env['rfid.reader'].sudo().search([('reader_id', '=', 'MACHINE01')], limit=1)
        prod_loc = env['stock.location'].sudo().search([('usage', '=', 'production')], limit=1)
        if reader and prod_loc and not reader.location_id:
            reader.write({'location_id': prod_loc.id})

        tag = env['rfid.tag'].sudo().search([('tag_uid', '=', 'OP001')], limit=1)
        if tag and not tag.product_id:
            tag.write({'product_id': product.id})

        return product

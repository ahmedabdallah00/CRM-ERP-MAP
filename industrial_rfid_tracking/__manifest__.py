{
    'name': 'Industrial RFID Tracking',
    'version': '18.0.1.5.0',
    'category': 'Manufacturing/IoT',
    'summary': 'RFID-based material and WIP tracking for textile manufacturing',
    'description': """
Industrial RFID Tracking for Digital Twin Integration
=====================================================

Track fabric rolls and product batches across knitting, cutting, sewing,
finishing, packaging, and warehouse stations using RFID readers.

Features:
---------
* RFID tag, reader, and event management
* Automatic manufacturing order and work order updates
* Stock moves and internal transfers on scan events
* REST API for edge devices (ESP32 / MQTT gateways)
* Dashboard for WIP, locations, reader status, and recent events
* Service layer prepared for future MQTT / OPC-UA / Omniverse integration
    """,
    'author': 'UNIDO Digital Twin Project',
    'website': 'https://www.unido.org',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'contacts',
        'crm',
        'stock',
        'mrp',
        'mail',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/sequences.xml',
        'data/config.xml',
        'data/factory_geo_demo.xml',
        'data/factory_geo_update.xml',
        'data/customer_locations_demo.xml',
        'data/mrp_demo.xml',
        'views/rfid_reader_views.xml',
        'views/rfid_tag_views.xml',
        'views/rfid_event_views.xml',
        'views/rfid_geo_views.xml',
        'views/rfid_customer_views.xml',
        'views/crm_lead_views.xml',
        'views/res_partner_views.xml',
        'views/menu_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
